import type { Client } from 'openapi-fetch'
import type { components, paths } from './generated/paths.js'
import type { RequestOptions } from './index.js'
import { researchRequest, signalOptions, validLabRequest } from './research-contract.js'
import type { ResearchResult } from './research-contract.js'

type FactorRequest = components['schemas']['FactorRequest']
type CandidateRequest = components['schemas']['CandidateRequest']
type CandidateValidationRequest = components['schemas']['CandidateValidationRequest']
type ModelEvaluationRequest = components['schemas']['ModelEvaluationRequest']
type LabReport = components['schemas']['LabReport']
type ScheduledResearchReviews = components['schemas']['ScheduledResearchReviews']
export type ScheduledResearchReview = components['schemas']['ScheduledResearchReview']
type StrategyCandidateList = components['schemas']['StrategyCandidateList']
export type ResearchReportKind = LabReport['summary']['kind']

export const researchReportKinds = [
  'factor',
  'strategy_candidate',
  'strategy_candidate_validation',
  'model_evaluation',
  'registered_model_evidence',
] as const
const digest = /^[a-f0-9]{64}$/u
const invalid = { ok: false, code: 'invalid_request' } as const

function boundedReport(report: LabReport): boolean {
  const { summary } = report
  if (report.research_only !== true || report.deployment_eligible !== false) return false
  if (summary.kind === 'factor') {
    return summary.windows.every((window, i) => {
      const previous = summary.windows[i - 1]
      const phase = i === 0 ? 'backtest' : i === 1 ? 'out_of_sample' : 'walk_forward'
      return (
        window.phase === phase &&
        window.start_ms < window.end_ms &&
        (previous === undefined || window.start_ms === previous.end_ms) &&
        (window.samples === 0
          ? window.latest_label_ms === null && window.earliest_cutoff_ms === null && window.latest_cutoff_ms === null
          : window.latest_label_ms !== null &&
            window.latest_label_ms >= window.start_ms &&
            window.latest_label_ms < window.end_ms &&
            window.earliest_cutoff_ms !== null &&
            window.latest_cutoff_ms !== null &&
            window.earliest_cutoff_ms <= window.latest_cutoff_ms &&
            window.latest_cutoff_ms < window.latest_label_ms) &&
        (window.status === 'observed' ? window.samples >= 3 && window.pearson_ic !== null : window.pearson_ic === null)
      )
    })
  }
  if (summary.kind === 'model_evaluation') {
    return (
      summary.last_original_label_ms < summary.first_signal_cutoff_ms &&
      summary.first_signal_cutoff_ms < summary.evaluation_start_ms &&
      summary.evaluation_start_ms < summary.evaluation_end_ms &&
      summary.evaluation_end_ms <= summary.last_label_end_ms &&
      summary.last_label_end_ms < summary.dataset.last_close_ms &&
      summary.forecast.samples === summary.training_mean_baseline.samples
    )
  }
  if (summary.kind === 'strategy_candidate_validation') {
    const { dataset, windows } = summary
    return (
      summary.discovery_archive_end_ms <= dataset.first_bar_ms &&
      windows.every((window, index) => {
        const previous = windows[index - 1]
        const isCombined = index === windows.length - 1
        const phase = index === 0 ? 'backtest' : index === 1 ? 'out_of_sample' : isCombined ? 'native' : 'walk_forward'
        return (
          window.phase === phase &&
          dataset.first_bar_ms < window.start_ms &&
          window.end_ms <= dataset.last_close_ms &&
          window.samples > 0 &&
          window.end_ms - window.start_ms === window.samples * 3_600_000 &&
          window.candidate.ready_samples <= window.samples &&
          window.baseline.ready_samples <= window.samples &&
          (isCombined
            ? window.start_ms === windows[0]?.start_ms && window.end_ms === previous?.end_ms
            : previous === undefined || window.start_ms === previous.end_ms)
        )
      })
    )
  }
  return true
}

export interface ResearchLabApi {
  factor(request: FactorRequest, options?: RequestOptions): Promise<ResearchResult<LabReport>>
  candidate(request: CandidateRequest, options?: RequestOptions): Promise<ResearchResult<LabReport>>
  validateCandidate(request: CandidateValidationRequest, options?: RequestOptions): Promise<ResearchResult<LabReport>>
  candidates(options?: RequestOptions): Promise<ResearchResult<StrategyCandidateList>>
  scheduledReviews(options?: RequestOptions): Promise<ResearchResult<ScheduledResearchReviews>>
  evaluate(request: ModelEvaluationRequest, options?: RequestOptions): Promise<ResearchResult<LabReport>>
  report(kind: ResearchReportKind, reportSha256: string, options?: RequestOptions): Promise<ResearchResult<LabReport>>
}

export function createLabApi(client: Client<paths>): ResearchLabApi {
  return {
    scheduledReviews(options: RequestOptions = {}) {
      return researchRequest(
        'ScheduledResearchReviews',
        () => client.GET('/api/v1/research/scheduled-reviews', signalOptions(options)),
        ({ items }) =>
          new Set(items.map((item) => item.symbol)).size === items.length &&
          items.every((item) => {
            const feedback = item.testnet_feedback
            return (
              item.window_end_ms < item.ready_at_ms &&
              item.ready_at_ms <= item.recorded_at_ms &&
              item.ready_at_ms < item.valid_until_ms &&
              item.forecast.samples === item.training_mean_baseline.samples &&
              (feedback === null ||
                (feedback.start_ms < item.window_end_ms &&
                  feedback.covered_ms <= item.window_end_ms - feedback.start_ms &&
                  feedback.total_cohorts >= feedback.cohorts.length))
            )
          }),
      )
    },
    candidates(options: RequestOptions = {}) {
      return researchRequest(
        'StrategyCandidateList',
        () => client.GET('/api/v1/research/candidates', signalOptions(options)),
        (data) =>
          new Set(data.items.map((item) => item.report_sha256)).size === data.items.length &&
          data.items.every((item, index) => index === 0 || item.created_at_ms <= data.items[index - 1]!.created_at_ms),
      )
    },
    factor(request: FactorRequest, options: RequestOptions = {}) {
      if (!validLabRequest('FactorRequest', request)) return Promise.resolve(invalid)
      return researchRequest(
        'LabReport',
        () => client.POST('/api/v1/research/factors', { body: request, ...signalOptions(options) }),
        (report) =>
          boundedReport(report) &&
          report.summary.kind === 'factor' &&
          report.summary.factor === request.factor &&
          report.summary.horizon_hours === request.horizon_hours &&
          report.summary.dataset.dataset_version === request.dataset_version,
      )
    },
    candidate(request: CandidateRequest, options: RequestOptions = {}) {
      if (!validLabRequest('CandidateRequest', request)) return Promise.resolve(invalid)
      return researchRequest(
        'LabReport',
        () => client.POST('/api/v1/research/candidates', { body: request, ...signalOptions(options) }),
        (report) => {
          const summary = report.summary
          return (
            boundedReport(report) &&
            summary.kind === 'strategy_candidate' &&
            summary.dataset.dataset_version === request.dataset_version &&
            summary.factor_report_sha256 === request.factor_report_sha256 &&
            summary.base_strategy.strategy_id === request.strategy.strategy_id &&
            summary.base_strategy.version === request.strategy.version &&
            summary.expected_relationship === request.expected_relationship &&
            request.parameters.every((parameter) =>
              summary.configuration.some((row) => row.name === parameter.name && row.value === parameter.value),
            )
          )
        },
      )
    },
    validateCandidate(request: CandidateValidationRequest, options: RequestOptions = {}) {
      if (!validLabRequest('CandidateValidationRequest', request)) return Promise.resolve(invalid)
      return researchRequest(
        'LabReport',
        () => client.POST('/api/v1/research/candidate-validations', { body: request, ...signalOptions(options) }),
        (report) =>
          boundedReport(report) &&
          report.summary.kind === 'strategy_candidate_validation' &&
          report.summary.candidate_report_sha256 === request.candidate_report_sha256 &&
          report.summary.dataset.dataset_version === request.dataset_version,
      )
    },
    evaluate(request: ModelEvaluationRequest, options: RequestOptions = {}) {
      if (!validLabRequest('ModelEvaluationRequest', request)) return Promise.resolve(invalid)
      return researchRequest(
        'LabReport',
        () => client.POST('/api/v1/research/model-evaluations', { body: request, ...signalOptions(options) }),
        (report) =>
          boundedReport(report) &&
          report.summary.kind === 'model_evaluation' &&
          report.summary.dataset.dataset_version === request.dataset_version &&
          report.summary.version_sha256 === request.version_sha256 &&
          report.summary.evaluation_end_ms === request.review.end_ms &&
          report.summary.review.end_ms === request.review.end_ms &&
          report.summary.review.forecast_gap_increase_bps === request.review.forecast_gap_increase_bps &&
          report.summary.review.native_gap_increase_bps === request.review.native_gap_increase_bps &&
          report.summary.training_evidence_sha256 === request.training_evidence_sha256,
      )
    },
    report(kind: ResearchReportKind, reportSha256: string, options: RequestOptions = {}) {
      if (!researchReportKinds.includes(kind) || !digest.test(reportSha256)) return Promise.resolve(invalid)
      return researchRequest(
        'LabReport',
        () =>
          client.GET('/api/v1/research/reports/{kind}/{report_sha256}', {
            params: { path: { kind, report_sha256: reportSha256 } },
            ...signalOptions(options),
          }),
        (report) => boundedReport(report) && report.summary.kind === kind && report.report_sha256 === reportSha256,
      )
    },
  }
}
