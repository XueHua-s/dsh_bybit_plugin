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

type SettlementPage = Product & Page & { settleCoin?: string | undefined }

const permissionGroups = {
  ContractTrade: ['Order', 'Position'],
  Spot: ['SpotTrade'],
  Derivatives: ['DerivativesTrade'],
  Options: ['OptionsTrade'],
  Wallet: ['AccountTransfer', 'SubMemberTransfer', 'SubMemberTransferList', 'Withdraw'],
} as const
export type AccountPermission = (typeof permissionGroups)[keyof typeof permissionGroups][number]

export function createBybitAccountReads(read: ReadRequest) {
  return {
    async permissions(signal?: AbortSignal) {
      const key = record(await read('/v5/user/query-api', {}, signal))
      const access = choice(key.readOnly, [0, 1]) === 1 ? ('read_only' as const) : ('read_write' as const)
      const raw = record(key.permissions)
      const permissions: AccountPermission[] = []
      for (const [group, allowed] of Object.entries(permissionGroups)) {
        if (!Object.hasOwn(raw, group)) continue
        const entries = list(raw[group], 64)
        requireWire(entries.every((entry) => typeof entry === 'string'))
        permissions.push(...allowed.filter((entry) => entries.includes(entry)))
      }
      return { access, permissions }
    },

    async connection(signal?: AbortSignal) {
      const account = record(await read('/v5/account/info', {}, signal))
      return {
        marginMode: choice(account.marginMode, marginModes),
        unifiedMarginStatus: choice(account.unifiedMarginStatus, [1, 3, 4, 5, 6]),
      }
    },

    async account(coin: string | undefined, signal?: AbortSignal) {
      const accountType = 'UNIFIED' as const
      const result = record(await read('/v5/account/wallet-balance', { accountType, coin }, signal))
      const accounts = list(result.list, 1)
      requireWire(accounts.length === 1)
      const account = record(accounts[0])
      requireWire(account.accountType === accountType)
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
