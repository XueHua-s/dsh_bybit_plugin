/** Schemas for existing public market facts and preview-only order intents. */
import { enumString, object } from './bybit-read-schema.js'

const string = { type: 'string' }
const number = { type: 'number' }
const integer = { type: 'integer' }
const category = enumString(['linear', 'spot'])
const environment = enumString(['live', 'demo', 'testnet'])
const array = (items: Record<string, unknown>) => ({ type: 'array', items })
const nullable = (value: Record<string, unknown>) => ({ oneOf: [value, { type: 'null' }] })
export const legacyInvalidArguments = object({
  ok: { type: 'boolean', const: false },
  code: enumString(['invalid_arguments']),
})
export const legacyWindow = {
  oneOf: [
    object({ bars: { type: 'integer', const: 0 } }),
    object({
      bars: integer,
      from: string,
      to: string,
      firstClose: number,
      lastClose: number,
      high: number,
      low: number,
      changePct: number,
    }),
  ],
}
const market = (kind: string, properties: Record<string, unknown>, required = Object.keys(properties)) =>
  object({ kind: enumString([kind]), ...properties }, ['kind', ...required])
const identity = { symbol: string, category }
const position = object(
  {
    symbol: string,
    side: enumString(['Buy', 'Sell']),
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
const preview = { sent: { type: 'boolean', const: false }, env: environment, reason: string }
const order = {
  ...preview,
  action: enumString(['create']),
  ...identity,
  side: enumString(['Buy', 'Sell']),
  qty: string,
  notionalUsd: number,
  markPrice: number,
}
const optionalReduction = { reduceOnly: { type: 'boolean', const: true } }

export const legacyMarketOutput = {
  market: {
    oneOf: [
      legacyInvalidArguments,
      market(
        'ticker',
        {
          ...identity,
          last: number,
          change24hPct: number,
          high24h: number,
          low24h: number,
          volume24h: number,
          turnover24h: number,
          bid: number,
          ask: number,
          markPrice: number,
          indexPrice: number,
          fundingRate: number,
          openInterest: number,
          time: integer,
        },
        [
          'symbol',
          'category',
          'last',
          'change24hPct',
          'high24h',
          'low24h',
          'volume24h',
          'turnover24h',
          'bid',
          'ask',
          'time',
        ],
      ),
      market('kline', {
        ...identity,
        interval: string,
        barCount: integer,
        window: legacyWindow,
        lastBars: array(array({ oneOf: [string, number] })),
      }),
      market('orderbook', { ...identity, bids: array(array(number)), asks: array(array(number)), time: integer }),
      market('funding', { symbol: string, history: array(object({ symbol: string, ratePct: number, time: integer })) }),
      market(
        'instrument',
        {
          ...identity,
          status: string,
          baseCoin: string,
          quoteCoin: string,
          contractType: string,
          qtyStep: string,
          minOrderQty: number,
          minNotionalUsd: number,
          tickSize: string,
          maxLeverage: number,
          fundingIntervalMinutes: number,
        },
        ['symbol', 'category', 'status', 'baseCoin', 'quoteCoin', 'minOrderQty'],
      ),
    ],
  },
  trade: {
    oneOf: [
      legacyInvalidArguments,
      object({
        ...preview,
        unavailable: { type: 'boolean', const: true },
        code: enumString(['execution_authority_unavailable']),
        action: enumString(['create', 'cancel', 'cancel_all', 'close']),
      }),
      object({ ...preview, action: enumString(['cancel']), ...identity, orderId: string }),
      object({ ...preview, action: enumString(['cancel_all']), ...identity }),
      object({ ...order, orderType: enumString(['Market']), ...optionalReduction }, [
        ...Object.keys(order),
        'orderType',
      ]),
      object(
        {
          ...order,
          orderType: enumString(['Limit']),
          price: string,
          timeInForce: enumString(['GTC']),
          ...optionalReduction,
        },
        [...Object.keys(order), 'orderType', 'price', 'timeInForce'],
      ),
      object({
        ...preview,
        action: enumString(['close']),
        ...identity,
        side: enumString(['Buy', 'Sell']),
        orderType: enumString(['Market']),
        qty: string,
        reduceOnly: { type: 'boolean', const: true },
        position,
      }),
    ],
  },
  instruments: {
    oneOf: [
      legacyInvalidArguments,
      object({
        category,
        total: integer,
        matched: integer,
        returned: integer,
        quotes: array(string),
        contractTypes: array(string),
        instruments: array(
          object(
            {
              symbol: string,
              quote: string,
              contractType: string,
              qtyStep: string,
              minNotionalUsd: nullable(number),
              tickSize: string,
              maxLeverage: nullable(number),
            },
            ['symbol', 'quote', 'minNotionalUsd', 'maxLeverage'],
          ),
        ),
        note: string,
      }),
    ],
  },
}
