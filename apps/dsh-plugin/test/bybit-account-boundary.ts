import assert from 'node:assert/strict'
import { rmSync } from 'node:fs'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import { BybitClient, BybitError } from '../dist/lib/bybit.js'
import { ctx, directory, disposers, stateFile, tools } from './integration-host-fixture.ts'
import { matchesOutputSchema } from './tool-output-schema.ts'

const apiKey = 'fixture-account-key-TAIL'
const apiSecret = 'fixture-account-signing-secret'
const providerText = 'untrusted provider text fixture'
const internalIp = '203.0.113.11'
const beforeFetch = globalThis.fetch
const requests: URL[] = []
let respond: (url: URL) => Response
let mockError: unknown
const success = (result: unknown) => Response.json({ retCode: 0, result })
const rejected = (retCode: number) => Response.json({ retCode, retMsg: `${providerText} ${apiKey}` })
const invalidResponse = { ok: false, code: 'invalid_exchange_response', retCode: null }

globalThis.fetch = async (input, init) => {
  const url = new URL(String(input))
  try {
    assert.equal(url.origin, 'https://api-testnet.bybit.com')
    assert.equal(init?.method, 'GET')
    const headers = new Headers(init?.headers)
    assert.ok(headers.get('x-bapi-api-key') === apiKey, 'Unexpected signing key')
    assert.match(headers.get('x-bapi-sign') ?? '', /^[0-9a-f]{64}$/u)
  } catch (error) {
    mockError = error
    throw error
  }
  requests.push(url)
  return respond(url)
}

async function account(args: Record<string, unknown>) {
  const tool = tools.get('bybit_account')
  assert.ok(tool)
  let result: unknown
  try {
    result = await tool.execute(args, { signal: undefined })
  } catch {
    assert.fail('The account tool must return a bounded failure value')
  }
  assert.equal(mockError, undefined)
  assertPrivateFieldsAbsent(result)
  assert.ok(matchesOutputSchema(tool.output.schema, result), 'Account response violated its output schema')
  return result
}

function assertPrivateFieldsAbsent(value: unknown) {
  const encoded = JSON.stringify(value)
  for (const privateValue of [apiKey, apiSecret, 'TAIL', providerText, internalIp]) {
    assert.ok(!encoded.includes(privateValue), 'Account response contained forbidden upstream data')
  }
}

try {
  apply(
    {
      ...ctx,
      credentials: {
        async resolve(name: string) {
          return { value: name === 'BQ_ACCOUNT_FIXTURE_KEY' ? apiKey : apiSecret }
        },
      },
    },
    {
      env: 'testnet',
      stateFile,
      credentialsFile: join(directory, 'unconfigured.json'),
      apiKeyEnv: 'BQ_ACCOUNT_FIXTURE_KEY',
      apiSecretEnv: 'BQ_ACCOUNT_FIXTURE_SECRET',
    },
  )
  respond = () =>
    success({
      apiKey,
      secret: apiSecret,
      note: providerText,
      ips: [internalIp],
      userID: 31337,
      inviterID: 0,
      isMaster: false,
      readOnly: 0,
      uta: 1,
      expiredAt: '2030-06-01T00:00:00.000Z',
      deadlineDay: 44,
      permissions: {
        ContractTrade: ['Order', 'Position', providerText],
        Wallet: ['AccountTransfer'],
        Extra: [apiSecret],
      },
    })
  assert.deepEqual(await account({ view: 'key' }), {
    view: 'key',
    env: 'testnet',
    isSubAccount: true,
    readOnly: false,
    uta: true,
    ipBinding: 'bound',
    permissions: { ContractTrade: ['Order', 'Position'], Wallet: ['AccountTransfer'] },
    expiredAt: Date.parse('2030-06-01T00:00:00Z'),
    deadlineDay: 44,
  })
  assert.equal(requests.at(-1)?.pathname, '/v5/user/query-api')

  const index = requests.length
  respond = (url) =>
    url.searchParams.get('accountType') === 'UNIFIED'
      ? rejected(10001)
      : success({
          list: [
            {
              accountType: 'CONTRACT',
              totalEquity: '24.50',
              totalAvailableBalance: '',
              coin: [{ coin: 'USDT', walletBalance: '24.50', usdValue: '24.50', note: providerText }],
            },
          ],
        })
  const balance = (await account({ view: 'balance' })) as Record<string, unknown>
  assert.deepEqual(
    { ...balance, time: 'recent' },
    {
      view: 'balance',
      env: 'testnet',
      accountType: 'CONTRACT',
      totalEquityUsd: 24.5,
      availableUsd: null,
      coins: [{ coin: 'USDT', walletBalance: 24.5, usdValue: 24.5 }],
      time: 'recent',
    },
  )
  assert.deepEqual(
    requests.slice(index).map((url) => url.searchParams.get('accountType')),
    ['UNIFIED', 'CONTRACT'],
  )

  const position = {
    symbol: 'BTCUSDT',
    positionIdx: 0,
    side: 'Buy',
    size: '0.01',
    avgPrice: '30000',
    markPrice: '30100',
    leverage: '2',
    unrealisedPnl: '1',
    liqPrice: '',
    takeProfit: '31000',
    stopLoss: '',
  }
  respond = () => success({ category: 'linear', list: [position], nextPageCursor: '' })
  assert.deepEqual(await account({ view: 'positions', symbol: 'btcusdt' }), {
    view: 'positions',
    env: 'testnet',
    category: 'linear',
    symbol: 'BTCUSDT',
    positions: [
      {
        symbol: 'BTCUSDT',
        side: 'Buy',
        size: 0.01,
        avgPrice: 30000,
        markPrice: 30100,
        leverage: 2,
        unrealizedPnlUsd: 1,
        takeProfit: 31000,
      },
    ],
  })
  respond = () => success({ category: 'linear', list: [{ ...position, side: providerText }], nextPageCursor: '' })
  assert.deepEqual(await account({ view: 'positions', symbol: 'BTCUSDT' }), invalidResponse)
  const beforeInvalidInput = requests.length
  assert.deepEqual(await account({ view: 'positions', category: 'spot' }), { ok: false, code: 'invalid_arguments' })
  assert.equal(requests.length, beforeInvalidInput)

  const order = {
    orderId: 'order-fixture',
    symbol: 'ETHUSDT',
    side: 'Sell',
    orderType: 'Limit',
    orderStatus: 'New',
    qty: '0.1',
    price: '1200',
    triggerPrice: '',
    createdTime: '1795689600000',
    orderLinkId: providerText,
  }
  respond = () => success({ category: 'spot', list: [order], nextPageCursor: '' })
  assert.deepEqual(await account({ view: 'orders', category: 'spot' }), {
    view: 'orders',
    env: 'testnet',
    category: 'spot',
    symbol: 'all',
    orders: [
      {
        orderId: 'order-fixture',
        symbol: 'ETHUSDT',
        side: 'Sell',
        orderType: 'Limit',
        orderStatus: 'New',
        qty: 0.1,
        price: 1200,
        createdTime: 1795689600000,
      },
    ],
  })
  assert.equal(requests.at(-1)?.searchParams.get('openOnly'), '0')
  assert.equal(requests.at(-1)?.searchParams.has('baseCoin'), false)

  respond = () => rejected(10004)
  assert.deepEqual(await account({ view: 'key' }), { ok: false, code: 'exchange_error', retCode: 10004 })
  const client = new BybitClient({ env: 'testnet', apiKey, apiSecret })
  const exchangeFailure = await client.apiKeyInfo().catch((error: unknown) => error)
  assert.ok(exchangeFailure instanceof BybitError)
  assert.equal(exchangeFailure.retCode, 10004)
  assertPrivateFieldsAbsent({ message: exchangeFailure.message, stack: exchangeFailure.stack, detail: exchangeFailure })
  respond = () => {
    throw new Error(providerText, { cause: new Error(apiSecret) })
  }
  assert.deepEqual(await account({ view: 'key' }), { ok: false, code: 'exchange_error', retCode: null })
  const networkFailure = await client.apiKeyInfo().catch((error: unknown) => error)
  assert.ok(networkFailure instanceof BybitError)
  assertPrivateFieldsAbsent({ message: networkFailure.message, stack: networkFailure.stack, detail: networkFailure })
  respond = () =>
    new Response(
      new ReadableStream({
        start(controller) {
          controller.error(new Error(providerText))
        },
      }),
    )
  assert.deepEqual(await account({ view: 'key' }), { ok: false, code: 'exchange_error', retCode: null })
  respond = () => Response.json({ retCode: providerText, result: {} })
  assert.deepEqual(await account({ view: 'key' }), invalidResponse)
  respond = () => success([providerText])
  assert.deepEqual(await account({ view: 'key' }), invalidResponse)
  console.log('ok compatibility account views validate signed data and suppress upstream credentials and error text')
} finally {
  globalThis.fetch = beforeFetch
  for (const dispose of disposers) dispose()
  rmSync(directory, { recursive: true, force: true })
}
