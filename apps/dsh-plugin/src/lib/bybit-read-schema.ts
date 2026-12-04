import { bybitPermissionGroups, walletAccountTypes } from './bybit-read-account.js'
import { contractTypes, instrumentStatuses } from './bybit-read-market.js'
import { marginModes, openStatuses, orderTypes } from './bybit-read-wire.js'

const string = { type: 'string' }
const integer = { type: 'integer' }
const number = { type: 'number' }
const boolean = { type: 'boolean' }
const environments = ['demo', 'testnet', 'live'] as const
const dataEnvironment = enumString(['testnet', 'live'])
const environment = enumString(environments)
const category = enumString(['linear', 'spot'])
const side = enumString(['Buy', 'Sell'])
const missing = { type: 'null' }

export function enumString(values: readonly string[]) {
  return { type: 'string', enum: [...values] }
}

export function object(properties: Record<string, unknown>, required = Object.keys(properties)) {
  return { type: 'object', properties, required, additionalProperties: false }
}

function array(items: Record<string, unknown>) {
  return { type: 'array', items }
}

function alternate(...choices: Record<string, unknown>[]) {
  return { oneOf: choices }
}

function nullable(schema: Record<string, unknown>) {
  return alternate(schema, missing)
}

const optionalString = nullable(string)
const success = { type: 'boolean', const: true }
const fail = { type: 'boolean', const: false }
const invalidArguments = object({ ok: fail, code: enumString(['invalid_arguments']) })
const failure = alternate(
  object({
    ok: fail,
    code: enumString(['cancelled', 'exchange_error', 'invalid_exchange_response', 'credentials_unavailable']),
    retCode: nullable(integer),
  }),
  object({
    ok: fail,
    code: enumString(['rate_limited', 'cooldown']),
    retCode: nullable(integer),
    retryAfterMs: integer,
  }),
)

const legacyPosition = object(
  {
    symbol: string,
    side,
    size: number,
    avgPrice: number,
    markPrice: number,
    leverage: number,
    unrealizedPnlUsd: number,
    liquidationPrice: number,
    takeProfit: number,
    stopLoss: number,
  },
  ['symbol', 'side', 'size', 'avgPrice', 'markPrice', 'leverage', 'unrealizedPnlUsd'],
)

const legacyOrder = object(
  {
    orderId: string,
    symbol: string,
    side,
    orderType: enumString(orderTypes),
    orderStatus: enumString(openStatuses),
    qty: number,
    price: number,
    triggerPrice: number,
    createdTime: integer,
  },
  ['orderId', 'symbol', 'side', 'orderType', 'orderStatus', 'qty', 'createdTime'],
)

const instrument = object({
  symbol: string,
  baseCoin: string,
  quoteCoin: string,
  status: enumString(instrumentStatuses),
  contractType: nullable(enumString(contractTypes)),
  qtyStep: string,
  tickSize: string,
  minOrderQty: optionalString,
  minOrderAmount: optionalString,
})

const marketFact = { ok: success, environment, dataEnvironment, category, symbol: string }
const market = (kind: string, data: Record<string, unknown>) =>
  object({
    ...marketFact,
    kind: enumString([kind]),
    data,
  })

export const bybitReadOutput = {
  legacyAccount: alternate(
    invalidArguments,
    failure,
    object({
      view: enumString(['balance']),
      env: environment,
      accountType: enumString(walletAccountTypes),
      totalEquityUsd: nullable(number),
      availableUsd: nullable(number),
      coins: array(object({ coin: string, walletBalance: number, usdValue: number })),
      time: integer,
    }),
    object({
      view: enumString(['positions']),
      env: environment,
      category: enumString(['linear']),
      symbol: string,
      positions: array(legacyPosition),
    }),
    object({ view: enumString(['orders']), env: environment, category, symbol: string, orders: array(legacyOrder) }),
    object({
      view: enumString(['key']),
      env: environment,
      isSubAccount: nullable(boolean),
      readOnly: boolean,
      uta: nullable(boolean),
      ipBinding: enumString(['bound', 'unbound', 'unknown']),
      permissions: object(
        Object.fromEntries(
          Object.entries(bybitPermissionGroups).map(([group, entries]) => [group, array(enumString(entries))]),
        ),
        [],
      ),
      expiredAt: nullable(integer),
      deadlineDay: nullable(integer),
    }),
  ),
  connection: alternate(
    invalidArguments,
    failure,
    object({
      ok: success,
      scope: enumString(['public']),
      environment,
      dataEnvironment,
      serverTimeMs: integer,
      latencyMs: integer,
    }),
    object({
      ok: success,
      scope: enumString(['signed']),
      environment,
      latencyMs: integer,
      marginMode: enumString(marginModes),
      unifiedMarginStatus: { type: 'integer', enum: [1, 3, 4, 5, 6] },
    }),
  ),
  account: alternate(
    invalidArguments,
    failure,
    object({
      ok: success,
      environment,
      scope: enumString(['signed']),
      accountType: enumString(['UNIFIED']),
      totalEquityUsd: optionalString,
      availableUsd: optionalString,
      coins: array(object({ coin: string, walletBalance: string, usdValue: string })),
    }),
  ),
  instruments: alternate(
    invalidArguments,
    failure,
    object({
      ok: success,
      environment,
      dataEnvironment,
      category,
      nextCursor: optionalString,
      returned: integer,
      truncated: { type: 'boolean' },
      instruments: array(instrument),
    }),
  ),
  market: alternate(
    invalidArguments,
    failure,
    market(
      'ticker',
      object({
        lastPrice: string,
        previous24hPrice: optionalString,
        high24h: optionalString,
        low24h: optionalString,
        volume24h: string,
        turnover24h: string,
        bestBid: optionalString,
        bestAsk: optionalString,
        markPrice: optionalString,
        indexPrice: optionalString,
        fundingRate: optionalString,
        openInterest: optionalString,
      }),
    ),
    market(
      'kline',
      object({
        interval: string,
        candles: array(
          object({
            startMs: integer,
            open: string,
            high: string,
            low: string,
            close: string,
            volume: string,
            turnover: string,
          }),
        ),
      }),
    ),
    market(
      'orderbook',
      object({
        timeMs: integer,
        bids: array(object({ price: string, size: string })),
        asks: array(object({ price: string, size: string })),
      }),
    ),
    market(
      'trades',
      object({
        trades: array(
          object({
            executionId: string,
            timeMs: integer,
            takerSide: side,
            price: string,
            size: string,
            crossSequence: optionalString,
          }),
        ),
      }),
    ),
    market('funding', object({ history: array(object({ timeMs: integer, rate: string })) })),
    market('instrument', instrument),
  ),
  positions: alternate(
    invalidArguments,
    failure,
    object({
      ok: success,
      scope: enumString(['signed']),
      environment,
      category: enumString(['linear']),
      symbol: optionalString,
      settleCoin: optionalString,
      nextCursor: optionalString,
      positions: array(
        object({
          symbol: string,
          positionIdx: { type: 'integer', enum: [0, 1, 2] },
          side,
          size: string,
          avgPrice: string,
          markPrice: string,
          unrealisedPnl: string,
          leverage: optionalString,
          liquidationPrice: optionalString,
          takeProfit: optionalString,
          stopLoss: optionalString,
        }),
      ),
    }),
  ),
  orders: alternate(
    invalidArguments,
    failure,
    object({
      ok: success,
      scope: enumString(['signed']),
      environment,
      category,
      symbol: optionalString,
      settleCoin: optionalString,
      nextCursor: optionalString,
      orders: array(
        object({
          orderId: string,
          symbol: string,
          side,
          orderType: enumString(orderTypes),
          status: enumString(openStatuses),
          qty: string,
          price: optionalString,
          triggerPrice: optionalString,
          createdTimeMs: integer,
        }),
      ),
    }),
  ),
}
