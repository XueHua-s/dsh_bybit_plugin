import { isIP } from 'node:net'
import { BybitReadRateLimit } from './bybit-error.js'
import {
  choice,
  clock,
  decimal,
  list,
  marginModes,
  openStatuses,
  optionalDecimal,
  orderTypes,
  pageCursor,
  product,
  productResult,
  quantity,
  record,
  requireWire,
  token,
} from './bybit-read-wire.js'
import type { Page, Product, ReadRequest } from './bybit-read-wire.js'
import type { WalletBalance } from './bybit-types.js'

type SettlementPage = Product & Page & { settleCoin?: string | undefined }

export const bybitPermissionGroups = {
  ContractTrade: ['Order', 'Position'],
  Spot: ['SpotTrade'],
  Derivatives: ['DerivativesTrade'],
  Options: ['OptionsTrade'],
  Wallet: ['AccountTransfer', 'SubMemberTransfer', 'SubMemberTransferList', 'Withdraw'],
} as const
type PermissionGroup = keyof typeof bybitPermissionGroups
export type AccountPermission = (typeof bybitPermissionGroups)[PermissionGroup][number]
export const walletAccountTypes = ['UNIFIED', 'CONTRACT', 'SPOT'] as const
export type WalletAccountType = (typeof walletAccountTypes)[number]

export type TestnetKeyDiagnostics = {
  ipBinding: 'bound' | 'unbound' | 'unknown'
  orderPermission: 'reported' | 'not_reported'
  additionalPermissions: 'reported' | 'not_reported' | 'unknown'
  availableBalance: 'positive' | 'non_positive' | 'unavailable'
}

export type ApiKeyInfo = {
  isSubAccount: boolean | null
  readOnly: boolean
  uta: boolean | null
  ipBinding: TestnetKeyDiagnostics['ipBinding']
  permissions: Partial<Record<PermissionGroup, AccountPermission[]>>
  expiredAt: number | null
  deadlineDay: number | null
}

function ipBinding(value: unknown): TestnetKeyDiagnostics['ipBinding'] {
  const entries: unknown[] | undefined = Array.isArray(value)
    ? value
    : typeof value === 'string' && value.length <= 2080
      ? value.split(',')
      : undefined
  if (
    entries === undefined ||
    entries.length > 32 ||
    !entries.every((ip): ip is string => typeof ip === 'string' && ip.length <= 64)
  )
    return 'unknown'
  const addresses = entries.map((ip) => ip.trim()).filter(Boolean)
  if (addresses.length === 0 || (addresses.length === 1 && addresses[0] === '*')) return 'unbound'
  return addresses.every((ip) => isIP(ip) !== 0) ? 'bound' : 'unknown'
}

function additionalPermissions(raw: Record<string, unknown>): TestnetKeyDiagnostics['additionalPermissions'] {
  let reported: TestnetKeyDiagnostics['additionalPermissions'] = 'not_reported'
  for (const [group, values] of Object.entries(raw)) {
    if (!Array.isArray(values) || values.length > 64 || !values.every((value) => typeof value === 'string')) {
      reported = 'unknown'
      continue
    }
    if (
      values.some((value) => value !== '' && (group !== 'ContractTrade' || (value !== 'Order' && value !== 'Position')))
    )
      return 'reported'
  }
  return reported
}

function walletAccount(value: unknown, accountType: WalletAccountType) {
  const accounts = list(record(value).list, 1)
  requireWire(accounts.length === 1)
  const account = record(accounts[0])
  requireWire(account.accountType === accountType)
  return account
}

async function readWallet<AccountType extends WalletAccountType>(
  read: ReadRequest,
  accountType: AccountType,
  coin: string | undefined,
  signal?: AbortSignal,
) {
  const account = walletAccount(await read('/v5/account/wallet-balance', { accountType, coin }, signal), accountType)
  const seen = new Set<string>()
  const coins = list(account.coin, 2000).map((value) => {
    const row = record(value)
    const name = token(row.coin)
    requireWire((coin === undefined || coin === name) && !seen.has(name))
    seen.add(name)
    return { coin: name, walletBalance: decimal(row.walletBalance), usdValue: decimal(row.usdValue) }
  })
  return {
    accountType,
    totalEquityUsd: optionalDecimal(account.totalEquity),
    availableUsd: optionalDecimal(account.totalAvailableBalance),
    coins,
  }
}

async function availableBalance(
  read: ReadRequest,
  signal?: AbortSignal,
): Promise<TestnetKeyDiagnostics['availableBalance']> {
  try {
    const wallet = walletAccount(
      await read('/v5/account/wallet-balance', { accountType: 'UNIFIED', coin: 'USDT' }, signal),
      'UNIFIED',
    )
    const amount = optionalDecimal(wallet.totalAvailableBalance)
    if (amount !== null) return Number(amount) > 0 ? 'positive' : 'non_positive'
  } catch {
    // Key information is still available when the wallet read fails.
  }
  return 'unavailable'
}

function keyPermissions(raw: Record<string, unknown>): Record<string, AccountPermission[]> {
  const permissions: Record<string, AccountPermission[]> = {}
  for (const [group, allowed] of Object.entries(bybitPermissionGroups)) {
    if (!Object.hasOwn(raw, group)) continue
    const entries = list(raw[group], 64)
    requireWire(entries.every((entry) => typeof entry === 'string'))
    const matches = allowed.filter((entry) => entries.includes(entry))
    if (matches.length > 0) permissions[group] = matches
  }
  return permissions
}

function expiryMs(value: unknown): number | null {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z$/u.test(value)) return null
  const expiry = Date.parse(value)
  return Number.isSafeInteger(expiry) && expiry > 0 ? expiry : null
}

export function createBybitAccountReads(read: ReadRequest, bindRead: () => Promise<ReadRequest>) {
  return {
    async permissions(signal?: AbortSignal, includeTestnetDiagnostics = false) {
      const signedRead = includeTestnetDiagnostics ? await bindRead() : read
      const key = record(await signedRead('/v5/user/query-api', {}, signal))
      const access = choice(key.readOnly, [0, 1]) === 1 ? ('read_only' as const) : ('read_write' as const)
      const raw = record(key.permissions)
      const permissions = Object.values(keyPermissions(raw)).flat()
      return {
        access,
        permissions,
        ...(includeTestnetDiagnostics
          ? {
              testnet: {
                ipBinding: ipBinding(key.ips),
                orderPermission: permissions.includes('Order') ? 'reported' : 'not_reported',
                additionalPermissions: additionalPermissions(raw),
                availableBalance: await availableBalance(signedRead, signal),
              } satisfies TestnetKeyDiagnostics,
            }
          : {}),
      }
    },

    async apiKeyInfo(signal?: AbortSignal): Promise<ApiKeyInfo> {
      const key = record(await read('/v5/user/query-api', {}, signal))
      return {
        isSubAccount: typeof key.isMaster === 'boolean' ? !key.isMaster : null,
        readOnly: choice(key.readOnly, [0, 1]) === 1,
        uta: key.uta === 1 ? true : key.uta === 0 ? false : null,
        ipBinding: ipBinding(key.ips),
        permissions: keyPermissions(record(key.permissions)),
        expiredAt: expiryMs(key.expiredAt),
        deadlineDay:
          typeof key.deadlineDay === 'number' && Number.isSafeInteger(key.deadlineDay) ? key.deadlineDay : null,
      }
    },

    async connection(signal?: AbortSignal) {
      const account = record(await read('/v5/account/info', {}, signal))
      return {
        marginMode: choice(account.marginMode, marginModes),
        unifiedMarginStatus: choice(account.unifiedMarginStatus, [1, 3, 4, 5, 6]),
      }
    },

    async account(coin: string | undefined, signal?: AbortSignal) {
      return readWallet(read, 'UNIFIED', coin, signal)
    },

    async walletBalance(accountType: WalletAccountType | undefined, signal?: AbortSignal): Promise<WalletBalance> {
      const signedRead = await bindRead()
      let lastError: unknown
      for (const type of accountType === undefined ? walletAccountTypes : [accountType]) {
        try {
          const wallet = await readWallet(signedRead, type, undefined, signal)
          return {
            accountType: wallet.accountType,
            totalEquityUsd: wallet.totalEquityUsd === null ? null : Number(wallet.totalEquityUsd),
            availableUsd: wallet.availableUsd === null ? null : Number(wallet.availableUsd),
            coins: wallet.coins.flatMap(({ coin, walletBalance, usdValue }) => {
              const balance = Number(walletBalance)
              return balance === 0 ? [] : [{ coin, walletBalance: balance, usdValue: Number(usdValue) }]
            }),
            time: Date.now(),
          }
        } catch (error) {
          if (signal?.aborted || error instanceof BybitReadRateLimit) throw error
          lastError = error
        }
      }
      throw lastError
    },

    async positions(scope: SettlementPage, signal?: AbortSignal) {
      const result = productResult(await read('/v5/position/list', scope, signal), scope)
      const seen = new Set<string>()
      const positions = list(result.list, scope.limit).flatMap((value) => {
        const { row, symbol } = product(value, scope)
        const size = quantity(row.size)
        if (Number(size) === 0) return []
        const positionIdx = choice(row.positionIdx, [0, 1, 2])
        const id = `${symbol}:${positionIdx}`
        requireWire(!seen.has(id))
        seen.add(id)
        return [
          {
            symbol,
            positionIdx,
            size,
            side: choice(row.side, ['Buy', 'Sell']),
            avgPrice: quantity(row.avgPrice, false),
            markPrice: quantity(row.markPrice, false),
            unrealisedPnl: decimal(row.unrealisedPnl),
            leverage: optionalDecimal(row.leverage),
            liquidationPrice: optionalDecimal(row.liqPrice),
            takeProfit: optionalDecimal(row.takeProfit),
            stopLoss: optionalDecimal(row.stopLoss),
          },
        ]
      })
      const nextCursor = pageCursor(result.nextPageCursor)
      requireWire(nextCursor === null || nextCursor !== scope.cursor)
      return { positions, nextCursor }
    },

    async orders(scope: SettlementPage, signal?: AbortSignal) {
      const result = productResult(await read('/v5/order/realtime', { ...scope, openOnly: 0 }, signal), scope)
      const seen = new Set<string>()
      const orders = list(result.list, scope.limit).map((value) => {
        const { row, symbol } = product(value, scope)
        const orderId = token(row.orderId, /^[A-Za-z0-9_-]{1,128}$/)
        requireWire(!seen.has(orderId))
        seen.add(orderId)
        return {
          orderId,
          symbol,
          side: choice(row.side, ['Buy', 'Sell']),
          orderType: choice(row.orderType, orderTypes),
          status: choice(row.orderStatus, openStatuses),
          qty: quantity(row.qty),
          price: optionalDecimal(row.price),
          triggerPrice: optionalDecimal(row.triggerPrice),
          createdTimeMs: clock(row.createdTime),
        }
      })
      const nextCursor = pageCursor(result.nextPageCursor)
      requireWire(nextCursor === null || nextCursor !== scope.cursor)
      return { orders, nextCursor }
    },
  }
}
