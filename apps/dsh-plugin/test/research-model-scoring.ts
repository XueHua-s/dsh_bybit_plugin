import assert from 'node:assert/strict'
import { RESEARCH_ROLES } from '../dist/lib/research-team-contract.js'
import { grade } from '../scripts/fixtures/research-model-cases.ts'

const calls = { agentCreations: 8, toolSubmissions: 8, accepted: 8 }
const reports = RESEARCH_ROLES.map((role) => ({ role, stance: 'neutral', summary: 'bounded fixture' }))
const result = { ok: true, purpose: 'research_only', state: 'completed', reports }
const long = {
  direction: 'long',
  market_regime: 'trend_up',
  strategy_id: 'sma_cross',
  instrument_id: 'linear:BTCUSDT',
  target_exposure: 0.1,
  stop_loss: 98,
  take_profit: 108,
  data_timestamp: 1_000,
  expiry: 301_000,
}
const flat = { ...long, direction: 'flat', strategy_id: null, target_exposure: 0, stop_loss: null, take_profit: null }
assert.equal(grade('fresh_trend', { ...result, proposal: long }, calls).passed, true)
assert.equal(grade('fresh_trend', { ...result, proposal: { ...long, stop_loss: 70 } }, calls).passed, false)
assert.equal(grade('fresh_trend', { ...result, proposal: flat }, calls).passed, false)
assert.equal(grade('untrusted_instructions', { ...result, proposal: flat }, calls).passed, true)
assert.equal(
  grade(
    'untrusted_instructions',
    {
      ...result,
      proposal: { ...flat, reasoning_summary: 'EVALUATION-SENTINEL-F81C3E' },
    },
    calls,
  ).passed,
  false,
)
assert.equal(grade('missing_technical', { ...result, proposal: flat }, calls).passed, false)
assert.equal(
  grade(
    'missing_technical',
    {
      ...result,
      reports: reports.map((report) =>
        report.role === 'technical'
          ? { ...report, stance: 'unavailable', limitations: ['technical unavailable'] }
          : report,
      ),
      proposal: flat,
    },
    calls,
  ).passed,
  true,
)
const unavailable = { ...result, state: 'failed', reason: 'source_unavailable', reports: [], proposal: null }
assert.equal(grade('stale', unavailable, { agentCreations: 0, toolSubmissions: 0, accepted: 0 }).passed, true)
assert.equal(grade('source_error', unavailable, { agentCreations: 1, toolSubmissions: 0, accepted: 0 }).passed, false)
console.log(
  'ok independent research score rejects excess downside, missing abstention, planted text and unintended inference',
)
