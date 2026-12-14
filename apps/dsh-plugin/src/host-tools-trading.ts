import { createHash } from 'node:crypto'
import { tradingSchema } from '@bybit-quant/quant-api-client'
import type { HostRuntime } from './host-runtime.js'
import { approve, approvalRequestId as mainnetRequestId, mutationFacts } from './lib/trading-approval.js'
import { enumString, object } from './lib/bybit-read-schema.js'
import { requestDemoEntryControl } from './lib/demo-entry-control.js'

const readEnvironments = ['internal_paper', 'demo', 'testnet', 'mainnet'] as const
const bookSchemas = ['TradingBook', 'DemoTradingBook', 'MainnetTradingBook'] as const
const controlEnvironments = ['internal_paper', 'testnet'] as const
const controlEnvironment = ['internal_paper'] as const
const approvalBudgetMs = 120_000
const invalid = { ok: false, code: 'invalid_arguments' } as const
const success = { type: 'boolean', const: true }
const failure = { type: 'boolean', const: false }
const failures = [
  'invalid_arguments',
  'paper_disabled',
  'control_disabled',
  'testnet_observation_disabled',
  'testnet_control_disabled',
  'demo_observation_disabled',
  'demo_control_disabled',
  'mainnet_observation_disabled',
  'mainnet_control_disabled',
  'approval_unavailable',
  'approval_rejected',
  'approval_cancelled',
  'environment_mismatch',
  'invalid_config',
  'invalid_symbol',
  'closed',
  'cancelled',
  'timeout',
  'network_error',
  'redirect_rejected',
  'response_too_large',
  'invalid_response',
  'not_found',
  'unavailable',
  'http_error',
  'authentication_required',
  'forbidden',
  'conflict',
  'invalid_request',
  'capability_unavailable',
] as const
const failed = object({ ok: failure, code: enumString(failures) })
const uncertain = object({
  ok: failure,
  code: enumString(['outcome_uncertain']),
  cause: enumString(failures),
  recovery: object({ action: enumString(['query_status']) }),
})
const paperSuccess = object({ ok: success, data: tradingSchema('PaperStatus') })
const testnetSuccess = object({ ok: success, data: tradingSchema('TestnetEntryReceipt') })
const demoSuccess = object({ ok: success, data: tradingSchema('DemoEntryReceipt') })
const mainnetGrant = object({ ok: success, data: tradingSchema('MainnetGranted') })
const mainnetStop = object({ ok: success, data: tradingSchema('MainnetStopped') })
const mainnetEmergency = object({ ok: success, data: tradingSchema('MainnetEmergencyStopped') })
const mainnetExit = object({ ok: success, data: tradingSchema('MainnetPositionExitApproved') })
const exitSymbol = /^[A-Z0-9]{1,24}USDT$/u
const orderDecimal = /^[0-9]{1,19}(?:\.[0-9]{1,18})?$/u
const commonFields = [
  'environment',
  'session_id',
  'generation',
  'capture_time_ms',
  'valuation_time_ms',
  'reconciliation_revision',
  'source',
  'protected',
] as const
const balanceFields = [
  'equity_usdt',
  'available_usdt',
  'ledger_balance_usdt',
  'realized_pnl_usdt',
  'unrealized_pnl_usdt',
] as const
const views = [
  {
    name: 'quant_get_portfolio',
    description: 'Read portfolio totals and row counts from the configured owner ledger.',
    fields: balanceFields,
  },
  {
    name: 'quant_get_positions',
    description: 'Read open positions from the configured owner ledger.',
    fields: ['positions'],
  },
  {
    name: 'quant_get_orders',
    description: 'Read working orders and pending reservations from the configured owner ledger.',
    fields: ['orders'],
  },
] as const
const controls = [
  {
    name: 'quant_start_paper_trading',
    action: 'start',
    reason: 'Start the configured synthetic trading session.',
    testnet: undefined,
    demo: undefined,
    mainnet: undefined,
  },
  {
    name: 'quant_stop_trading',
    action: 'stop',
    reason: 'Stop new admissions and stop the configured synthetic trading session.',
    testnet: { action: 'freeze', reason: 'Freeze new Testnet entries on the configured session.' },
    demo: { action: 'freeze', reason: 'Freeze new Demo entries on the configured session. Do not close positions.' },
    mainnet: { action: 'stop', reason: 'Revoke entry authority and retire the native order worker.' },
  },
  {
    name: 'quant_emergency_stop',
    action: 'emergencyStop',
    reason:
      'Protect the synthetic trading session, cancel tracked working orders where possible, and stop its native worker.',
    testnet: {
      action: 'stop',
      reason: 'Stop new Testnet entries and initiate cancellation of tracked Testnet orders on the configured session.',
    },
    demo: {
      action: 'stop',
      reason:
        'Stop new Demo entries. Request cancellation only for separately configured managed orders; unverified outcomes remain pending or unknown. Do not close positions.',
    },
    mainnet: {
      action: 'emergency',
      reason:
        'Revoke order admission and authorize cancellation of tracked working orders. Position exits require separate approval.',
    },
  },
] as const

export function registerTradingTools({ ctx, tool, paper, demo, testnet, mainnet, settings }: HostRuntime): void {
  const owners = {
    internal_paper: { enabled: true, book: paper.book },
    demo: { enabled: settings.env === 'demo', book: demo.book },
    testnet: { enabled: settings.env === 'testnet', book: testnet.book },
    mainnet: { enabled: settings.env === 'live', book: mainnet.book },
  }
  for (const view of views) {
    const fields = [...commonFields, ...view.fields]
    const portfolio = view.name === 'quant_get_portfolio'
    const counters = portfolio ? { position_count: { type: 'integer' }, open_order_count: { type: 'integer' } } : {}
    const projections = bookSchemas.map((schema) => {
      const keys = schema === 'MainnetTradingBook' ? [...fields, 'reconciliation_complete'] : fields
      const properties = tradingSchema(schema).properties as Record<string, unknown>
      const projection = Object.fromEntries(keys.map((key) => [key, properties[key]]))
      return object({ ok: success, data: object({ ...projection, ...counters }) })
    })
    ctx.tools.register(
      tool({
        name: view.name,
        description: view.description,
        parameters: object({ environment: enumString(readEnvironments) }),
        concurrent: true,
        outputSchema: { oneOf: [...projections, failed] },
        async run(args, { signal }) {
          if (!Object.hasOwn(args, 'environment') || Object.keys(args).length !== 1) return invalid
          const environment = readEnvironments.find((value) => value === args.environment)
          if (environment === undefined) return invalid
          const owner = owners[environment]
          if (!owner.enabled) return { ok: false, code: 'environment_mismatch' }
          const result = await owner.book(signal)
          if (!result.ok) return { ok: false, code: result.code }
          const counts = { position_count: result.data.positions.length, open_order_count: result.data.orders.length }
          const completeness =
            'reconciliation_complete' in result.data
              ? { reconciliation_complete: result.data.reconciliation_complete }
              : {}
          return {
            ok: true,
            data: {
              ...Object.fromEntries(fields.map((key) => [key, result.data[key]])),
              ...completeness,
              ...(portfolio ? counts : {}),
            },
          }
        },
      }),
    )
  }

  const demoRequestId = /^[A-Za-z0-9_.:-]{1,128}$/u
  ctx.tools.register(
    tool({
      name: 'quant_get_demo_order',
      description: 'Read the durable outcome of one Demo order by its original request ID.',
      parameters: object({ request_id: { type: 'string', pattern: demoRequestId.source } }),
      concurrent: true,
      outputSchema: { oneOf: [object({ ok: success, data: tradingSchema('DemoCommand') }), failed] },
      async run(args, { signal }) {
        if (
          Object.keys(args).length !== 1 ||
          typeof args.request_id !== 'string' ||
          !demoRequestId.test(args.request_id)
        )
          return invalid
        if (settings.env !== 'demo') return { ok: false, code: 'environment_mismatch' }
        return mutationFacts(await demo.command(args.request_id, signal))
      },
    }),
  )

  ctx.tools.register(
    tool({
      name: 'quant_get_demo_cancellation',
      description: 'Read the linked Demo order state for a journaled cancellation request.',
      parameters: object({ request_id: { type: 'string', pattern: demoRequestId.source } }),
      concurrent: true,
      outputSchema: { oneOf: [object({ ok: success, data: tradingSchema('DemoCommand') }), failed] },
      async run(args, { signal }) {
        if (
          Object.keys(args).length !== 1 ||
          typeof args.request_id !== 'string' ||
          !demoRequestId.test(args.request_id)
        )
          return invalid
        if (settings.env !== 'demo') return { ok: false, code: 'environment_mismatch' }
        return mutationFacts(await demo.cancellation(args.request_id, signal))
      },
    }),
  )

  ctx.tools.register(
    tool({
      name: 'quant_get_demo_observation',
      description: 'Read the Demo owner connectivity, reconciliation and independently configured stop scope.',
      parameters: object({ environment: enumString(['demo']) }),
      concurrent: true,
      outputSchema: { oneOf: [object({ ok: success, data: tradingSchema('DemoOwnerStatus') }), failed] },
      async run(args, { signal }) {
        if (Object.keys(args).length !== 1 || args.environment !== 'demo') return invalid
        if (settings.env !== 'demo') return { ok: false, code: 'environment_mismatch' }
        return mutationFacts(await demo.status(signal))
      },
    }),
  )
  ctx.tools.register(
    tool({
      name: 'quant_get_mainnet_observation',
      description: 'Read the Mainnet owner authorization, connectivity and reconciliation status.',
      parameters: object({ environment: enumString(['mainnet']) }),
      concurrent: true,
      outputSchema: { oneOf: [object({ ok: success, data: tradingSchema('MainnetOwnerStatus') }), failed] },
      async run(args, { signal }) {
        if (Object.keys(args).length !== 1 || args.environment !== 'mainnet') return invalid
        if (settings.env !== 'live') return { ok: false, code: 'environment_mismatch' }
        return mutationFacts(await mainnet.status(signal, true))
      },
    }),
  )

  const enableName = 'quant_enable_live_trading'
  ctx.tools.register(
    tool({
      name: enableName,
      description:
        'Request a time-limited Mainnet IOC entry grant under the operator policy. Requires one-time DSH approval. Query quant_get_mainnet_observation for effective status.',
      parameters: object({
        environment: enumString(['mainnet']),
        duration_seconds: { type: 'integer', minimum: 1, maximum: Number.MAX_SAFE_INTEGER },
      }),
      timeoutMs: approvalBudgetMs,
      outputSchema: { oneOf: [mainnetGrant, failed, uncertain] },
      async run(args, exec) {
        const duration = args.duration_seconds
        if (
          Object.keys(args).length !== 2 ||
          args.environment !== 'mainnet' ||
          typeof duration !== 'number' ||
          !Number.isSafeInteger(duration) ||
          duration < 1
        )
          return invalid
        if (settings.env !== 'live') return { ok: false, code: 'environment_mismatch' }
        if (mainnet.control === undefined) return { ok: false, code: 'mainnet_control_disabled' }
        const requestId = mainnetRequestId('enable', exec)
        if (requestId === undefined) return { ok: false, code: 'approval_unavailable' }
        if (exec.signal?.aborted) return { ok: false, code: 'approval_cancelled' }
        const opts = exec.signal === undefined ? {} : { signal: exec.signal }
        const result = await mainnet.control.prepare(requestId, duration, opts)
        if (!result.ok) return { ok: false, code: result.code }
        const preview = result.data
        const reason = [
          `Authorize Mainnet IOC orders for ${preview.account_ref} / ${preview.session_id} for ${preview.duration_seconds} seconds.`,
          `Symbols ${preview.symbols.join(', ')}. Generation ${preview.generation}. Reconciliation revision ${preview.reconciliation_revision}.`,
          ...(preview.strategy_roster?.length
            ? [
                `Unattended strategies: ${preview.strategy_roster.map((s) => `${s.symbol} ${s.strategy_id}@${s.strategy_version} (${s.evidence_digest})`).join(', ')}.`,
              ]
            : []),
          `Minimum available margin ${preview.minimum_available_margin_usdt} USDT. Maximum order ${preview.max_order_notional_usdt} USDT. Maximum total exposure ${preview.max_total_notional_usdt} USDT.`,
        ].join(' ')
        const approval = await approve(ctx, enableName, reason, exec)
        if (approval !== undefined) return { ok: false, code: approval }
        if (exec.signal?.aborted) return { ok: false, code: 'approval_cancelled' }
        const approvalRef = createHash('sha256').update(requestId).update(preview.preview_digest).digest('hex')
        return mutationFacts(await mainnet.control.confirm(preview, approvalRef, opts))
      },
    }),
  )

  const exitName = 'quant_reduce_mainnet_position'
  const exitFields = ['environment', 'symbol', 'quantity', 'limit_price']
  ctx.tools.register(
    tool({
      name: exitName,
      description:
        'Request one Mainnet reduce-only exit against a signed one-way position. An optional condition specifies a stop-loss or take-profit limit. DSH requests separate one-time approval. Query quant_get_mainnet_observation for the outcome.',
      parameters: object(
        {
          environment: enumString(['mainnet']),
          symbol: { type: 'string', pattern: exitSymbol.source },
          quantity: { type: 'string', pattern: orderDecimal.source },
          limit_price: { type: 'string', pattern: orderDecimal.source },
          condition: object({
            action: enumString(['stop_loss', 'take_profit']),
            trigger_price: { type: 'string', pattern: orderDecimal.source },
          }),
        },
        exitFields,
      ),
      timeoutMs: approvalBudgetMs,
      outputSchema: { oneOf: [mainnetExit, failed, uncertain] },
      async run(args, exec) {
        const { symbol, quantity, limit_price, condition } = args
        if (
          !Object.keys(args).every((key) => key === 'condition' || exitFields.includes(key)) ||
          args.environment !== 'mainnet' ||
          typeof symbol !== 'string' ||
          !exitSymbol.test(symbol) ||
          typeof quantity !== 'string' ||
          !orderDecimal.test(quantity) ||
          typeof limit_price !== 'string' ||
          !orderDecimal.test(limit_price)
        )
          return invalid
        let trigger
        if (condition !== undefined) {
          if (
            condition === null ||
            typeof condition !== 'object' ||
            Object.keys(condition).length !== 2 ||
            !('action' in condition) ||
            (condition.action !== 'stop_loss' && condition.action !== 'take_profit') ||
            !('trigger_price' in condition) ||
            typeof condition.trigger_price !== 'string' ||
            !orderDecimal.test(condition.trigger_price)
          )
            return invalid
          trigger = { action: condition.action, trigger_price: condition.trigger_price } as const
        }
        if (settings.env !== 'live') return { ok: false, code: 'environment_mismatch' }
        if (mainnet.control === undefined) return { ok: false, code: 'mainnet_control_disabled' }
        const requestId = mainnetRequestId('exit', exec)
        if (requestId === undefined) return { ok: false, code: 'approval_unavailable' }
        if (exec.signal?.aborted) return { ok: false, code: 'approval_cancelled' }
        const opts = exec.signal === undefined ? {} : { signal: exec.signal }
        const result = await mainnet.control.prepareExit(
          requestId,
          { symbol, quantity, limit_price, ...(trigger === undefined ? {} : { condition: trigger }) },
          opts,
        )
        if (!result.ok) return { ok: false, code: result.code }
        const preview = result.data
        const direction = preview.side === 'sell' ? 'long' : 'short'
        const reviewed = preview.condition
        const order = `Submit one reduce-only ${reviewed?.time_in_force ?? 'IOC'} ${preview.side} of ${preview.quantity} at limit ${preview.limit_price} USDT.`
        const reason = [
          `Reduce Mainnet ${preview.account_ref} / ${preview.session_id}, generation ${preview.generation}, reconciliation revision ${preview.reconciliation_revision}.`,
          `${preview.symbol} current ${direction} position ${preview.position_quantity}. ${order}`,
          ...(reviewed == null
            ? []
            : [
                `${reviewed.action === 'stop_loss' ? 'Stop-loss' : 'Take-profit'} triggers when ${reviewed.trigger_basis} ${reviewed.trigger_direction === 'rise' ? 'rises' : 'falls'} to ${reviewed.trigger_price} USDT.`,
                'A working conditional order may outlast the approval window. A price gap can leave a triggered limit unfilled.',
              ]),
          `Preview expires at ${new Date(preview.approval_expires_at_ms).toISOString()}. Execution authority lasts up to 120 seconds after approval, within the launcher cutoff.`,
          'Confirmation revokes new entry authority. The order remains subject to execution risk checks.',
        ].join(' ')
        const approval = await approve(ctx, exitName, reason, exec)
        if (approval !== undefined) return { ok: false, code: approval }
        if (exec.signal?.aborted) return { ok: false, code: 'approval_cancelled' }
        const proof = createHash('sha256').update(requestId).update(preview.preview_digest).digest('hex')
        return mutationFacts(await mainnet.control.confirmExit(preview, proof, opts))
      },
    }),
  )

  for (const control of controls) {
    const testnetAction = control.testnet
    const demoAction = control.demo
    const mainnetAction = control.mainnet
    const description =
      testnetAction === undefined ? control.reason : `${control.reason} For Testnet, ${testnetAction.reason}`
    ctx.tools.register(
      tool({
        name: control.name,
        description: `${description}${demoAction === undefined ? '' : ` For Demo, ${demoAction.reason}`}${mainnetAction === undefined ? '' : ` For Mainnet, ${mainnetAction.reason}`} Requires one-time DSH approval and the configured environment's control capability. Query the environment status after an uncertain result.`,
        parameters: object({
          environment: enumString(
            mainnetAction !== undefined
              ? readEnvironments
              : testnetAction === undefined
                ? controlEnvironment
                : controlEnvironments,
          ),
        }),
        timeoutMs: approvalBudgetMs,
        outputSchema: {
          oneOf: [
            paperSuccess,
            ...(testnetAction === undefined ? [] : [testnetSuccess]),
            ...(demoAction === undefined ? [] : [demoSuccess]),
            ...(mainnetAction === undefined
              ? []
              : [mainnetAction.action === 'emergency' ? mainnetEmergency : mainnetStop]),
            failed,
            uncertain,
          ],
        },
        async run(args, exec) {
          if (!Object.hasOwn(args, 'environment') || Object.keys(args).length !== 1) return invalid
          if (args.environment === 'demo' && demoAction !== undefined) {
            return requestDemoEntryControl({ ctx, demo, settings }, { name: control.name, ...demoAction }, exec)
          }
          if (args.environment === 'mainnet' && mainnetAction !== undefined) {
            if (settings.env !== 'live') return { ok: false, code: 'environment_mismatch' }
            if (mainnet.control === undefined || mainnet.sessionId === undefined)
              return { ok: false, code: 'mainnet_control_disabled' }
            const requestId = mainnetRequestId(mainnetAction.action, exec)
            if (requestId === undefined) return { ok: false, code: 'approval_unavailable' }
            const approval = await approve(
              ctx,
              control.name,
              `Mainnet session ${mainnet.sessionId}. ${mainnetAction.reason}`,
              exec,
            )
            if (approval !== undefined) return { ok: false, code: approval }
            if (exec.signal?.aborted) return { ok: false, code: 'approval_cancelled' }
            const opts = exec.signal === undefined ? {} : { signal: exec.signal }
            if (mainnetAction.action === 'emergency') {
              const approvalRef = createHash('sha256').update(requestId).update(':approval').digest('hex')
              return mutationFacts(await mainnet.control.emergencyStop(requestId, approvalRef, opts))
            }
            return mutationFacts(await mainnet.control.stop(requestId, opts))
          }
          let dispatch
          let reason
          if (args.environment === 'internal_paper') {
            const denied = paper.controlAvailability()
            if (denied) return denied
            dispatch = paper[control.action]
            reason = control.reason
          } else if (args.environment === 'testnet' && testnetAction !== undefined) {
            if (settings.env !== 'testnet') return { ok: false, code: 'environment_mismatch' }
            if (!testnet.controlConfigured) return { ok: false, code: 'testnet_control_disabled' }
            dispatch = (signal?: AbortSignal) => testnet.changeEntry(testnetAction.action, signal)
            reason = testnetAction.reason
          } else {
            return invalid
          }
          const approval = await approve(ctx, control.name, reason, exec)
          if (approval !== undefined) return { ok: false, code: approval }
          if (exec.signal?.aborted) return { ok: false, code: 'approval_cancelled' }
          const result = await dispatch(exec.signal)
          if (result.ok) return { ok: true, data: result.data }
          return mutationFacts(result)
        },
      }),
    )
  }
}
