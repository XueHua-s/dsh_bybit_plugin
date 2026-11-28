/** Loaded by the official Cordis CLI only in the deliberately isolated lifecycle smoke. */
import { createHash } from 'node:crypto'
import { readFileSync, renameSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'

// The install tool can register before HMR. Start this hot-activation probe
// only after the disposable profile has both services.
export const inject = ['tools', 'pluginManager', 'hmr', 'skills']

type Result = {
  application?: string
  changed?: boolean
  stage?: string
  restartReason?: string
  error?: { code?: string; diagnostic?: string }
}
type Update = { step?: string; result: Result; restore?: Result }
type Config = {
  registry: string
  packageName: string
  versions: [string, string, string]
  local: { directory: string; original: string; candidate: string }
  statePaths: string[]
  skillProbe: { names: string[]; provider: string; upgradeMarker: string }
}

type SkillLookup = { cwd: string; signal: AbortSignal }
type SkillSummary = {
  name: string
  provider: string
  invocation: { modelInvocable: boolean; userInvocable: boolean }
  source: string
}
interface Context {
  tools: {
    get(
      name: string,
    ):
      | { execute(args: Record<string, string>, options: { signal: AbortSignal; callId: string }): Promise<unknown> }
      | undefined
  }
  skills: {
    list(options: SkillLookup): Promise<SkillSummary[]>
    get(name: string, options: SkillLookup): Promise<(SkillSummary & { content: string }) | undefined>
  }
  pluginManager: {
    listBundles(): Promise<Array<{ name: string; version?: string; source?: string }>>
    updateBundle(name: string, version: string, options: { registry: string }): Promise<Update>
  }
  effect(factory: () => () => void): void
}

export function apply(ctx: Context): void {
  const home = process.env.DSH_HOME
  if (!home || process.env.BYBIT_BUNDLE_SMOKE_HOME !== home) throw new Error('isolated lifecycle probe required')
  const config = JSON.parse(readFileSync(join(home, 'probe-input.json'), 'utf8')) as Config
  const output = join(home, 'probe-result.json')
  const publish = (receipt: unknown) => {
    writeFileSync(`${output}.tmp`, JSON.stringify(receipt))
    renameSync(`${output}.tmp`, output)
  }
  const controller = new AbortController()
  ctx.effect(() => () => controller.abort())
  void exercise(ctx, home, config, controller.signal).then(publish, (error: unknown) => {
    publish({ error: String(error) })
  })
}

async function exercise(ctx: Context, home: string, config: Config, signal: AbortSignal) {
  const {
    registry,
    packageName,
    versions: [original, upgrade, broken],
    local,
    statePaths,
  } = config
  const readyBy = Date.now() + 8_000
  let manager = ctx.tools.get('plugin_manager')
  while (!manager && Date.now() < readyBy) {
    await delay(50, undefined, { signal })
    manager = ctx.tools.get('plugin_manager')
  }
  if (!manager) throw new Error('official plugin_manager tool is missing')
  const hashState = () =>
    statePaths.map((file) =>
      createHash('sha256')
        .update(readFileSync(join(home, 'bybit-quant', file)))
        .digest('hex'),
    )
  const baseline = JSON.stringify(hashState())
  const tool = (action: string, target: string, step: string) =>
    manager
      .execute(
        { action, target, registry },
        { signal: AbortSignal.any([signal, AbortSignal.timeout(45_000)]), callId: `bundle-smoke-${step}` },
      )
      .then((raw) => decoded(raw) as Result)

  const bybitReadTools = [
    'bybit_test_connection',
    'bybit_get_account',
    'bybit_list_instruments',
    'bybit_get_market_data',
    'bybit_get_positions',
    'bybit_get_orders',
  ]

  const marketAnalysisTools = [
    'quant_analyze_market',
    'quant_detect_market_regime',
    'quant_get_market_trades',
    'quant_get_instrument_metadata',
    'quant_get_venue_strategy_evidence',
  ]

  const strategyTools = [
    'quant_list_strategies',
    'quant_get_strategy_details',
    'quant_select_strategy',
    'quant_get_strategy_performance',
    'quant_run_backtest',
    'quant_compare_strategies',
  ]

  const labTools = [
    'quant_research_factor',
    'quant_generate_strategy_candidate',
    'quant_evaluate_strategy_candidate',
    'quant_evaluate_model',
    'quant_get_research_report',
  ]
  const tradingTools = [
    'quant_get_portfolio',
    'quant_get_positions',
    'quant_get_orders',
    'quant_get_demo_order',
    'quant_get_demo_cancellation',
    'quant_start_paper_trading',
    'quant_stop_trading',
    'quant_emergency_stop',
    'quant_enable_live_trading',
    'quant_get_mainnet_observation',
    'quant_reduce_mainnet_position',
  ]

  async function check(step: string, expected: string | undefined) {
    const bundle = (await ctx.pluginManager.listBundles()).find((row) => row.name === packageName)
    const backtest = ctx.tools.get('quant_backtest')
    const strategyPlan = ctx.tools.get('quant_get_testnet_strategy_plan')
    const strategyReceipt = ctx.tools.get('quant_get_testnet_strategy_receipt')
    const strategySubmit = ctx.tools.get('quant_request_testnet_strategy')
    const installed = expected !== undefined
    const researchTools = [
      'quant_start_research_team',
      'quant_get_research_team',
      'quant_submit_research_report',
      'quant_analyze_sentiment',
      'quant_get_research_reference',
    ]
    if (
      bundle?.version !== expected ||
      Boolean(backtest) !== installed ||
      Boolean(strategyPlan) !== installed ||
      Boolean(strategyReceipt) !== installed ||
      strategySubmit !== undefined ||
      [
        ...researchTools,
        ...bybitReadTools,
        ...marketAnalysisTools,
        ...strategyTools,
        ...labTools,
        ...tradingTools,
      ].some((name) => Boolean(ctx.tools.get(name)) !== installed)
    ) {
      throw new Error(`${step}: unexpected Bundle version or default tool registration`)
    }
    if (installed) {
      for (const name of [
        'bybit_get_account',
        ...marketAnalysisTools,
        ...strategyTools,
        ...labTools,
        ...tradingTools,
      ]) {
        const definition = ctx.tools.get(name)
        const denied = decoded(
          await definition?.execute({ unsupported: 'probe' }, { signal, callId: `bundle-smoke-${step}-${name}` }),
        )
        if (JSON.stringify(denied) !== '{"ok":false,"code":"invalid_arguments"}') {
          throw new Error(`${step}: ${name} accepted unsupported input`)
        }
      }
    }
    if (JSON.stringify(hashState()) !== baseline) throw new Error(`${step}: state files changed`)
    await checkSkills(ctx, config.skillProbe, { cwd: home, signal }, installed, expected === upgrade)
    return backtest
  }

  await check('before install', undefined)
  applied('install', await tool('install_bundle', `${packageName}@${original}`, 'install'))
  const installedTool = await check('install', original)
  const updated = await ctx.pluginManager.updateBundle(packageName, upgrade, { registry })
  applied('upgrade', updated.result)
  const upgradedTool = await check('upgrade', upgrade)
  if (upgradedTool === installedTool) throw new Error('upgrade reused the previous Host tool')
  const rejected = await ctx.pluginManager.updateBundle(packageName, broken, { registry })
  if (rejected.step !== 'install' || rejected.result.application !== 'failed') {
    throw new Error(`broken upgrade: expected failed install, got ${rejected.step}/${rejected.result.application}`)
  }
  applied('automatic restore', rejected.restore)
  const restoredTool = await check('automatic restore', upgrade)
  if (restoredTool === upgradedTool) throw new Error('restore reused the unloaded Host tool')
  applied('uninstall', await tool('remove_bundle', packageName, 'remove'))
  await check('uninstall', undefined)

  async function checkLocalSource(protocol: 'link:' | 'file:') {
    const installed = (await ctx.pluginManager.listBundles()).find((row) => row.name === packageName)
    if (!installed?.source?.startsWith(protocol)) throw new Error(`expected local Bundle source ${protocol}`)
  }

  applied('link Bundle', await tool('install_bundle', local.directory, 'link'))
  await check('link', original)
  await checkLocalSource('link:')
  const linkedUpdate = await ctx.pluginManager.updateBundle(packageName, upgrade, { registry })
  if (
    linkedUpdate.step !== 'check' ||
    linkedUpdate.result.error?.code !== 'invalid-spec' ||
    linkedUpdate.result.changed
  ) {
    throw new Error('automatic update must refuse a linked Bundle without changing it')
  }
  await check('refused linked update', original)
  await checkLocalSource('link:')

  applied('remove linked Bundle', await tool('remove_bundle', packageName, 'remove-link'))
  await check('remove linked Bundle', undefined)
  applied('install packed Bundle', await tool('install_bundle', local.candidate, 'packed'))
  await check('packed candidate', upgrade)
  await checkLocalSource('file:')
  applied('remove candidate Bundle', await tool('remove_bundle', packageName, 'remove-candidate'))
  await check('remove candidate Bundle', undefined)
  applied('reinstall previous packed Bundle', await tool('install_bundle', local.original, 'previous-packed'))
  await check('previous packed Bundle', original)
  await checkLocalSource('file:')
  applied('remove packed Bundle', await tool('remove_bundle', packageName, 'remove-packed'))
  await check('remove packed Bundle', undefined)

  return {
    ok: true,
    installed: original,
    upgraded: upgrade,
    rejected: { version: broken, code: rejected.result.error?.code },
    restored: upgrade,
    linkedCutover: {
      automaticUpdateRefused: true,
      packedVersion: upgrade,
      restoredArchiveVersion: original,
    },
    removed: true,
    statePreserved: true,
    activatedTradingTools: tradingTools,
    activatedLabTools: labTools,
    activatedStrategyTools: strategyTools,
    activatedMarketAnalysisTools: marketAnalysisTools,
    activatedBybitReadTools: bybitReadTools,
    activatedSkills: config.skillProbe.names,
    skillLoaderVerified: true,
  }
}

function decoded(raw: unknown): unknown {
  return typeof raw === 'string' ? (JSON.parse(raw) as unknown) : raw
}

async function checkSkills(
  ctx: Context,
  probe: Config['skillProbe'],
  options: SkillLookup,
  installed: boolean,
  upgraded: boolean,
): Promise<void> {
  const catalog = await ctx.skills.list(options)
  const loader = ctx.tools.get('skill')
  if (loader === undefined) throw new Error('official skill loader tool is missing')
  for (const name of probe.names) {
    const entry = catalog.find((skill) => skill.name === name)
    const definition = await ctx.skills.get(name, options)
    if (!installed) {
      if (entry !== undefined || definition !== undefined) throw new Error(`inactive Bundle left Skill ${name}`)
      continue
    }
    const markerExpected = upgraded && name === probe.names[0]
    if (
      entry?.provider !== probe.provider ||
      entry.source !== 'bundled' ||
      !entry.invocation.modelInvocable ||
      !entry.invocation.userInvocable ||
      !definition?.content ||
      definition.content.includes(probe.upgradeMarker) !== markerExpected
    ) {
      throw new Error(`unexpected bundled catalog or definition for Skill ${name}`)
    }
    const value = decoded(await loader.execute({ name }, { signal: options.signal, callId: `bundle-skill-${name}` }))
    if (value === null || typeof value !== 'object' || !('content' in value) || value.content !== definition.content) {
      throw new Error(`official skill loader did not return the installed body of ${name}`)
    }
  }
}

function applied(step: string, result: Result | undefined) {
  if (result?.application !== 'applied' || result.changed !== true) {
    const reason = result?.restartReason ?? result?.error?.code ?? 'unknown'
    const diagnostic = result?.error?.diagnostic?.slice(0, 1200) ?? ''
    throw new Error(
      `${step}: ${result?.application ?? 'no result'}/${result?.stage ?? 'unknown'}/${reason} ${diagnostic}`.trim(),
    )
  }
}
