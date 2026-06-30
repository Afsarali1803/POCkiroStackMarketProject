const BASE = '/api'

export interface ScanRequest {
  as_of?: string
  top_n?: number
  min_score?: number
  max_per_sector?: number
  exclude?: string[]
  request_id?: string
  tickers?: string[]
  debug?: boolean
  ignore_regime?: boolean
  relaxed_mode?: boolean
}

export interface TickerDebugTrace {
  symbol: string
  sector: string
  rs_rank: number
  hard_filter_pass: boolean
  hard_filter_fail_reason: string | null
  stage2_pass: boolean
  confluence_pass: boolean
  confluence_count: number
  close: number | null
  sma50: number | null
  sma200: number | null
  sma50_slope_pct: number | null
  rvol: number | null
  elder_color: string | null
  composite_score: number | null
  final_score: number | null
  volume_subscore: number | null
  structure_subscore: number | null
  pattern_subscore: number | null
  rs_subscore: number | null
  minervini_pass: boolean | null
  minervini_pass_count: number | null
  stine_pass: boolean | null
  pattern_name: string | null
  pattern_confirmed: boolean | null
  pattern_confidence: number | null
  rejection_stage: string
  rejection_reason: string | null
}

export interface PatternResult {
  name: string
  confirmed: boolean
  confidence: number
  pivot: number
  base_height: number
  base_low: number
}

export interface Candidate {
  symbol: string
  sector: string
  signal: 'BUY' | 'WATCH' | 'AVOID'
  final_score: number
  composite_score: number
  stage: number
  pattern: PatternResult | null
  strategies_passing: string[]
  minervini_pass_count: number
  rs_rank: number
  rmv15: number
  rvol_today: number
  atr_14: number
  extension_severity: number
  chasing: boolean
  entry_zone: [number, number]
  stop: number
  risk_pct: number
  target_1: number
  target_2: number
  position_size_hint_pct_account: number
  thesis: string
  failed_reason?: string | null
}

export interface TickerRejection {
  symbol: string
  rejection_stage: string
  rejection_reason: string
  detail: string
  composite_score: number | null
  final_score: number | null
  minervini_pass_count: number | null
  elder_color: string | null
  rs_rank: number | null
  stine_pass: boolean | null
  volume_subscore: number | null
}

export interface ScanResult {
  scan_id: string
  as_of: string
  horizon_days: number
  config_hash: string
  market_regime: 'risk_on' | 'risk_off'
  spy_close: number
  spy_ema21: number
  universe_size_after_liquidity: number
  candidates_passing_all_gates: number
  candidates_returned: number
  api_calls_used: number
  results: Candidate[]
  failed_tickers: TickerRejection[]
  debug_traces: TickerDebugTrace[] | null
}

export interface HealthResponse {
  status: string
  as_of: string
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ message: res.statusText }))
    throw new Error(err?.detail?.message || err?.message || `HTTP ${res.status}`)
  }
  return res.json()
}

export const api = {
  health: () => request<HealthResponse>('/health'),

  scan: (req: ScanRequest) =>
    request<ScanResult>('/scan', {
      method: 'POST',
      body: JSON.stringify(req),
    }),

  getScan: (scanId: string) => request<ScanResult>(`/scan/${scanId}`),

  getTicker: (symbol: string, asOf?: string) =>
    request<Record<string, unknown>>(
      `/ticker/${symbol}${asOf ? `?as_of=${asOf}` : ''}`
    ),
}
