import type * as React from 'react'
import type { Engine } from './lib/engine.js'
import type { createTestnetObserver } from './lib/engine-testnet.js'

type EngineStatus = Awaited<ReturnType<Engine['status']>>
type NativeStatus = Awaited<ReturnType<ReturnType<typeof createTestnetObserver>['status']>>

async function read<T>(view: 'engine' | 'testnet', signal: AbortSignal): Promise<T> {
  const response = await fetch(`/api/bybit-quant?view=${view}`, { signal, headers: { accept: 'application/json' } })
  if (!response.ok) throw new Error('engine_unavailable')
  return (await response.json()) as T
}

/** Keeps the separately operated engine visible without coupling it to chart polling. */
export function enginePanel(react: Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>) {
  const h = react.createElement
  return function EnginePanel() {
    const [status, setStatus] = react.useState<EngineStatus | null>(null)
    const [native, setNative] = react.useState<NativeStatus | null>(null)
    const [loading, setLoading] = react.useState(false)
    const [requested, setRequested] = react.useState(0)
    react.useEffect(() => {
      if (requested === 0) return
      const controller = new AbortController()
      setLoading(true)
      void Promise.allSettled([
        read<EngineStatus>('engine', controller.signal),
        read<NativeStatus>('testnet', controller.signal),
      ]).then(([market, owner]) => {
        if (controller.signal.aborted) return
        setStatus(market.status === 'fulfilled' ? market.value : null)
        setNative(owner.status === 'fulfilled' ? owner.value : null)
        setLoading(false)
      })
      return () => controller.abort()
    }, [requested])
    const summary = loading
      ? 'Checking… / 检查中…'
      : status === null
        ? requested === 0
          ? 'Not checked / 尚未检查'
          : 'Unavailable / 无法连接'
        : status.ok
          ? `${status.data.status} · ${status.data.supervisor_state}`
          : status.code
    return h(
      'section',
      { className: 'bq-card', style: { marginTop: '12px' } },
      h('h2', { className: 'bq-card-title' }, 'Quant engine / 量化引擎 · Linear Testnet'),
      h('div', { role: 'status' }, summary),
      native?.ok !== true
        ? h(
            'p',
            { className: 'bq-hint' },
            'Public market ingestion only; account, reconciliation and execution readiness unknown. / 仅公共行情采集；账户、对账和执行状态未知。',
          )
        : null,
      status?.ok
        ? h(
            'div',
            null,
            `Market ready / 行情就绪: ${String(status.data.ready)} · Execution / 执行: ${status.data.execution.status}`,
          )
        : null,
      native?.ok
        ? h(
            'div',
            { role: 'status' },
            native.data.entry_mode === 'stop'
              ? 'Testnet stopped / 测试网已急停'
              : native.data.entry_mode === 'freeze'
                ? 'Testnet entries frozen / 测试网开仓已冻结'
                : 'Testnet entry freeze cleared / 测试网开仓冻结已解除',
            ' · ',
            native.data.reconciliation_fresh ? 'Reconciled / 对账有效' : 'Awaiting reconciliation / 等待对账',
            ` · Managed orders pending / 待对账受管订单: ${native.data.managed_pending}`,
          )
        : native && native.code !== 'testnet_observation_disabled'
          ? h('div', { role: 'status' }, 'Testnet status unavailable / 测试网状态不可用')
          : null,
      native?.ok && native.data.native_restart_count !== undefined
        ? h('div', null, `Nautilus: ${native.data.native_state} · Restarts / 重启: ${native.data.native_restart_count}`)
        : null,
      native?.ok && typeof native.data.native_acceptance_latency_ms === 'number'
        ? h(
            'div',
            null,
            `Last native order acceptance / 最近原生订单受理耗时 · ${native.data.native_acceptance_latency_ms.toFixed(1)} ms`,
          )
        : null,
      native?.ok && native.data.strategy_grant_active
        ? h('div', { role: 'status' }, 'Testnet strategy grant active / 测试网策略授权有效')
        : null,
      h(
        'button',
        {
          type: 'button',
          className: 'bq-button',
          disabled: loading,
          onClick: () => setRequested((value) => value + 1),
        },
        'Check engine / 检查引擎',
      ),
    )
  }
}
