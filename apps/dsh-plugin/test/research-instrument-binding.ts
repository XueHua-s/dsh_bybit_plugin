/** Instrument bindings use the normal persisted read and HTTP panel, without modifying any saved bytes. */
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { createResearchStore } from '../dist/lib/research-team-store.js'
import { record } from '../dist/lib/research-team-contract.js'

type Host = {
  call(name: string, args: Record<string, unknown>): Promise<Record<string, unknown>>
  panel(query?: string): Promise<{ status: number; body: Record<string, unknown> }>
}
export async function checkResearchInstrumentBinding(
  host: Host,
  legacy: Record<string, unknown>,
  completed: Record<string, unknown>,
  directory: string,
): Promise<void> {
  const store = createResearchStore(directory)
  async function readTerminal(value: Record<string, unknown>, accepted: boolean) {
    const job: Record<string, unknown> & { jobId: string } = { ...structuredClone(value), jobId: randomUUID() }
    store.append(job.jobId, 'terminal', job)
    const path = join(directory, `${job.jobId}.terminal.json`)
    const bytes = readFileSync(path)
    const saved = store.read(job.jobId, 'terminal')!
    const output = await host.call('quant_get_research_team', { jobId: job.jobId })
    const panel = await host.panel(`?job=${job.jobId}`)
    if (accepted) {
      assert.equal(output.ok, true)
      assert.equal(output.record_sha256, saved.record_sha256)
      assert.deepEqual(output.request, job.request)
      assert.deepEqual(output.snapshot, job.snapshot)
      assert.equal(panel.status, 200)
      assert.equal(record(panel.body.job).state, job.state)
      assert.deepEqual(record(panel.body.job).instrument, job.request)
    } else {
      assert.deepEqual(output, { ok: false, code: 'research_record_unavailable' })
      assert.deepEqual(panel, { status: 503, body: { ok: false, code: 'unavailable' } })
    }
    assert.deepEqual(readFileSync(path), bytes, 'both accepted and refused reads must preserve exact stored bytes')
    assert.deepEqual(store.read(job.jobId, 'terminal'), saved, 'no repair, re-hash or append during a read')
    return record(output)
  }
  const lawful = await readTerminal(legacy, true)
  assert.deepEqual(record(record(lawful.snapshot).facts), record(record(legacy.snapshot).facts))
  // Change only request; both snapshot and proposal remain internally valid and checksummed.
  for (const changed of [{ symbol: 'ETHUSDT' }, { category: 'spot' }]) {
    const mismatch = structuredClone(legacy)
    mismatch.request = { ...record(mismatch.request), ...changed }
    await readTerminal(mismatch, false)
  }
  const spot = structuredClone(legacy)
  record(spot.request).category = 'spot'
  const snapshot = record(spot.snapshot)
  snapshot.category = 'spot'
  snapshot.strategyIds = []
  record(record(snapshot.facts).strategy).ideas = []
  const sentiment = record(record(snapshot.facts).sentiment)
  sentiment.fundingRatePct = null
  sentiment.fundingHistoryPct = null
  sentiment.openInterest = null
  Object.assign(record(spot.proposal), {
    instrument_id: `spot:${snapshot.symbol}`,
    direction: 'flat',
    strategy_id: null,
    target_exposure: 0,
    stop_loss: null,
    take_profit: null,
  })
  await readTerminal(spot, true)
  const failed = structuredClone(legacy)
  Object.assign(failed, { state: 'failed', reason: 'source_unavailable', snapshot: null, reports: [], proposal: null })
  await readTerminal(failed, true)
  const badProposal = structuredClone(legacy)
  record(badProposal.proposal).instrument_id = 'linear:ETHUSDT'
  await readTerminal(badProposal, false)
  const badReports = structuredClone(legacy)
  assert.ok(Array.isArray(badReports.reports))
  badReports.reports = badReports.reports.slice(1)
  await readTerminal(badReports, false)

  for (const accepted of [true, false]) {
    const id = randomUUID()
    const request = { ...record(completed.request), ...(accepted ? {} : { symbol: 'ETHUSDT' }) }
    store.append(id, 'started', {
      jobId: id,
      request,
      startedAt: completed.startedAt,
      purpose: completed.purpose,
      model: completed.model,
    })
    store.append(id, 'provisional', {
      jobId: id,
      purpose: completed.purpose,
      frozen_research: completed.frozen_research,
    })
    const paths = ['started', 'provisional'].map((phase) => join(directory, `${id}.${phase}.json`))
    const bytes = paths.map((path) => readFileSync(path))
    const value = await host.call('quant_get_research_team', { jobId: id })
    const panel = await host.panel(`?job=${id}`)
    if (accepted) {
      assert.equal(value.state, 'unsealed')
      assert.deepEqual(value.frozen_research, completed.frozen_research)
      assert.equal(panel.status, 200)
      assert.equal(record(panel.body.job).state, 'unsealed')
    } else {
      assert.deepEqual(value, { ok: false, code: 'research_record_unavailable' })
      assert.deepEqual(panel, { status: 503, body: { ok: false, code: 'unavailable' } })
    }
    paths.forEach((path, index) => assert.deepEqual(readFileSync(path), bytes[index]))
  }
  console.log(
    'ok research instrument binding: legacy linear/spot and failures remain readable; request/snapshot/proposal/report and provisional mismatches refuse tool/HTTP reads without rewriting bytes',
  )
}
