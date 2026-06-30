import React, { useState } from 'react'
import ContentLayout from '@cloudscape-design/components/content-layout'
import Header from '@cloudscape-design/components/header'
import SpaceBetween from '@cloudscape-design/components/space-between'
import Container from '@cloudscape-design/components/container'
import FormField from '@cloudscape-design/components/form-field'
import Input from '@cloudscape-design/components/input'
import Button from '@cloudscape-design/components/button'
import Alert from '@cloudscape-design/components/alert'
import Spinner from '@cloudscape-design/components/spinner'
import ColumnLayout from '@cloudscape-design/components/column-layout'
import Box from '@cloudscape-design/components/box'
import Badge from '@cloudscape-design/components/badge'
import ExpandableSection from '@cloudscape-design/components/expandable-section'
import KeyValuePairs from '@cloudscape-design/components/key-value-pairs'

import { api } from '../api/client'

function SignalBadge({ signal }: { signal: string }) {
  const color = signal === 'BUY' ? 'green' : signal === 'WATCH' ? 'blue' : 'red'
  return <Badge color={color}>{signal}</Badge>
}

function CheckRow({ label, pass }: { label: string; pass: boolean }) {
  return (
    <Box>
      <span style={{ marginRight: 8 }}>{pass ? '✅' : '❌'}</span>
      {label}
    </Box>
  )
}

export function TickerPage() {
  const [symbol, setSymbol] = useState('')
  const [asOf, setAsOf]     = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError]   = useState<string | null>(null)
  const [data, setData]     = useState<Record<string, any> | null>(null)

  const handleLookup = async () => {
    if (!symbol.trim()) return
    setLoading(true)
    setError(null)
    setData(null)
    try {
      const result = await api.getTicker(symbol.trim().toUpperCase(), asOf || undefined)
      setData(result as Record<string, any>)
    } catch (e: any) {
      setError(e.message || 'Lookup failed')
    } finally {
      setLoading(false)
    }
  }

  const hf   = data?.hard_filters
  const s2   = data?.stage2
  const strat = data?.strategies
  const ext  = data?.extension
  const sb   = data?.score_breakdown
  const pat  = data?.pattern
  const trade = data?.trade

  return (
    <ContentLayout
      header={
        <Header
          variant="h1"
          description="Run the full pipeline on a single ticker and inspect every intermediate signal."
        >
          Ticker Debug Lookup
        </Header>
      }
    >
      <SpaceBetween size="l">
        <Container header={<Header variant="h2">Lookup</Header>}>
          <SpaceBetween size="s" direction="horizontal">
            <FormField label="Symbol">
              <Input
                value={symbol}
                onChange={e => setSymbol(e.detail.value)}
                placeholder="NVDA"
                onKeyDown={e => e.detail.key === 'Enter' && handleLookup()}
              />
            </FormField>
            <FormField label="As-of Date (optional)">
              <Input
                value={asOf}
                onChange={e => setAsOf(e.detail.value)}
                placeholder="2026-06-27"
              />
            </FormField>
            <Box padding={{ top: 'xl' }}>
              <Button variant="primary" onClick={handleLookup} loading={loading}>
                Analyze
              </Button>
            </Box>
          </SpaceBetween>
        </Container>

        {error && <Alert type="error" header="Error">{error}</Alert>}
        {loading && <Box textAlign="center"><Spinner size="large" /></Box>}

        {data && !loading && (
          <SpaceBetween size="m">
            {/* Summary */}
            <Container
              header={
                <Header
                  variant="h2"
                  actions={<SignalBadge signal={data.signal} />}
                >
                  {data.symbol} — {data.sector}
                </Header>
              }
            >
              <ColumnLayout columns={4} borders="vertical">
                <div><Box variant="awsui-key-label">Final Score</Box><Box variant="h2">{data.final_score?.toFixed(1)}</Box></div>
                <div><Box variant="awsui-key-label">Composite</Box><Box variant="h2">{data.composite_score?.toFixed(1)}</Box></div>
                <div><Box variant="awsui-key-label">As-of</Box><Box>{data.as_of}</Box></div>
                <div><Box variant="awsui-key-label">API Calls</Box><Box>{data.api_calls_used}</Box></div>
              </ColumnLayout>
            </Container>

            {/* Hard Filters */}
            {hf && (
              <Container header={<Header variant="h2">Hard Filters</Header>}>
                <SpaceBetween size="xs">
                  <CheckRow label="H1: Close above SMA200" pass={hf.H1_above_sma200} />
                  <CheckRow label="H2: ≥50% above 52-week low" pass={hf.H2_dist_above_52w_low} />
                  <CheckRow label="H3: ≤35% below 52-week high" pass={hf.H3_dist_below_52w_high} />
                  <CheckRow label="H4: No close below SMA50 in last 5 sessions" pass={hf.H4_no_close_below_sma50_last5} />
                  <CheckRow label="H5: No earnings within 10 trading days" pass={hf.H5_earnings_clear} />
                  {hf.failing_rule && <Alert type="error">Failing rule: {hf.failing_rule}</Alert>}
                </SpaceBetween>
              </Container>
            )}

            {/* Stage 2 */}
            {s2 && (
              <Container header={<Header variant="h2">Stage 2 Classification {s2.is_stage2 ? '✅' : '❌'}</Header>}>
                <SpaceBetween size="xs">
                  <CheckRow label="Close > SMA50 > SMA200" pass={s2.close_gt_sma50_gt_sma200} />
                  <CheckRow label="SMA50 slope > +0.3%" pass={s2.sma50_slope_ok} />
                  <CheckRow label="SMA200 slope ≥ 0%" pass={s2.sma200_slope_ok} />
                  <CheckRow label="Close ≥ 1.30× 52w low" pass={s2.low52w_mult_ok} />
                  <CheckRow label="Close ≥ 0.75× 52w high" pass={s2.high52w_mult_ok} />
                </SpaceBetween>
              </Container>
            )}

            {/* Pattern */}
            {pat && (
              <Container header={<Header variant="h2">Pattern: {pat.name}</Header>}>
                <ColumnLayout columns={3} borders="vertical">
                  <div><Box variant="awsui-key-label">Confirmed</Box><Box>{pat.confirmed ? 'Yes ✅' : 'No'}</Box></div>
                  <div><Box variant="awsui-key-label">Confidence</Box><Box>{(pat.confidence * 100).toFixed(0)}%</Box></div>
                  <div><Box variant="awsui-key-label">Pivot</Box><Box>${pat.pivot?.toFixed(2)}</Box></div>
                  <div><Box variant="awsui-key-label">Base Height</Box><Box>${pat.base_height?.toFixed(2)}</Box></div>
                  <div><Box variant="awsui-key-label">Base Low</Box><Box>${pat.base_low?.toFixed(2)}</Box></div>
                </ColumnLayout>
              </Container>
            )}

            {/* Strategies */}
            {strat && (
              <Container header={<Header variant="h2">Strategy Confluence {strat.confluence_ok ? '✅' : '❌'} ({strat.confluence_count}/3)</Header>}>
                <SpaceBetween size="s">
                  <CheckRow label={`Minervini (${strat.minervini_pass_count}/10 checks)`} pass={strat.minervini_pass} />
                  <CheckRow label="Stine 30-Week Superstock" pass={strat.stine_pass} />
                  <CheckRow label={`Elder Weekly Impulse (${strat.elder_color})`} pass={strat.elder_pass} />
                  <ExpandableSection headerText="Minervini check details">
                    <SpaceBetween size="xs">
                      {strat.minervini_checks && Object.entries(strat.minervini_checks).map(([k, v]) => (
                        <CheckRow key={k} label={k.replace(/_/g, ' ')} pass={v as boolean} />
                      ))}
                    </SpaceBetween>
                  </ExpandableSection>
                </SpaceBetween>
              </Container>
            )}

            {/* Score Breakdown */}
            {sb && (
              <Container header={<Header variant="h2">Score Breakdown</Header>}>
                <ColumnLayout columns={3} borders="vertical">
                  <div><Box variant="awsui-key-label">Volume (max 40)</Box><Box variant="h3">{sb.volume_subscore?.toFixed(1)}</Box></div>
                  <div><Box variant="awsui-key-label">Structure (max 30)</Box><Box variant="h3">{sb.structure_subscore?.toFixed(1)}</Box></div>
                  <div><Box variant="awsui-key-label">Pattern (max 20)</Box><Box variant="h3">{sb.pattern_subscore?.toFixed(1)}</Box></div>
                  <div><Box variant="awsui-key-label">RS Rank (max 10)</Box><Box variant="h3">{sb.rs_subscore?.toFixed(1)}</Box></div>
                  <div><Box variant="awsui-key-label">Composite</Box><Box variant="h2">{sb.composite_score?.toFixed(1)}</Box></div>
                  <div><Box variant="awsui-key-label">Final Score</Box><Box variant="h2">{sb.final_score?.toFixed(1)}</Box></div>
                </ColumnLayout>
              </Container>
            )}

            {/* Extension */}
            {ext && (
              <Container header={<Header variant="h2">Extension / Chase</Header>}>
                <ColumnLayout columns={2} borders="vertical">
                  <div><Box variant="awsui-key-label">Severity</Box><Box variant="h3">{ext.severity}</Box></div>
                  <div><Box variant="awsui-key-label">Chasing?</Box><Box>{ext.chasing ? <Badge color="red">YES — WATCH</Badge> : 'No'}</Box></div>
                </ColumnLayout>
                {ext.flags?.length > 0 && (
                  <Box padding={{ top: 's' }}>
                    {ext.flags.map((f: string) => <Badge key={f} color="severity-medium">{f}</Badge>)}
                  </Box>
                )}
              </Container>
            )}

            {/* Trade */}
            {trade && !trade.reject_reason && (
              <Container header={<Header variant="h2">Trade Setup</Header>}>
                <ColumnLayout columns={3} borders="vertical">
                  <div><Box variant="awsui-key-label">Entry Zone</Box><Box>${trade.entry_zone?.[0]?.toFixed(2)} – ${trade.entry_zone?.[1]?.toFixed(2)}</Box></div>
                  <div><Box variant="awsui-key-label">Stop</Box><Box>${trade.stop?.toFixed(2)}</Box></div>
                  <div><Box variant="awsui-key-label">Risk %</Box><Box>{trade.risk_pct?.toFixed(1)}%</Box></div>
                  <div><Box variant="awsui-key-label">Target 1</Box><Box>${trade.target_1?.toFixed(2)}</Box></div>
                  <div><Box variant="awsui-key-label">Target 2</Box><Box>${trade.target_2?.toFixed(2)}</Box></div>
                  <div><Box variant="awsui-key-label">Position Size Hint</Box><Box>{(trade.position_size_hint_pct_account * 100)?.toFixed(1)}% of account</Box></div>
                </ColumnLayout>
              </Container>
            )}
            {trade?.reject_reason && (
              <Alert type="warning" header="Trade Geometry Rejected">{trade.reject_reason}</Alert>
            )}
          </SpaceBetween>
        )}
      </SpaceBetween>
    </ContentLayout>
  )
}
