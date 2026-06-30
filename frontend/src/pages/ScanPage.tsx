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
import StatusIndicator from '@cloudscape-design/components/status-indicator'
import Badge from '@cloudscape-design/components/badge'
import Table from '@cloudscape-design/components/table'
import Box from '@cloudscape-design/components/box'
import ColumnLayout from '@cloudscape-design/components/column-layout'
import Checkbox from '@cloudscape-design/components/checkbox'
import Textarea from '@cloudscape-design/components/textarea'
import ExpandableSection from '@cloudscape-design/components/expandable-section'

import { api, ScanResult, Candidate, TickerRejection } from '../api/client'

function SignalBadge({ signal }: { signal: string }) {
  const color = signal === 'BUY' ? 'green' : signal === 'WATCH' ? 'blue' : 'red'
  return <Badge color={color}>{signal}</Badge>
}

function RegimeIndicator({ regime }: { regime: string }) {
  return regime === 'risk_on'
    ? <StatusIndicator type="success">Risk On</StatusIndicator>
    : <StatusIndicator type="warning">Risk Off</StatusIndicator>
}

function ScoreBar({ score }: { score: number }) {
  const pct = Math.min(100, Math.max(0, score))
  const color = pct >= 70 ? '#1d8348' : pct >= 50 ? '#d4ac0d' : '#c0392b'
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <div style={{ flex: 1, background: '#e0e0e0', borderRadius: 4, height: 8 }}>
        <div style={{ width: `${pct}%`, background: color, height: 8, borderRadius: 4 }} />
      </div>
      <span style={{ fontWeight: 600, minWidth: 36 }}>{pct.toFixed(1)}</span>
    </div>
  )
}

function StageBadge({ stage, failedReason }: { stage: number; failedReason?: string | null }) {
  if (failedReason) return <Badge color="red">⚠ Relaxed</Badge>
  return <Badge color="green">Stage {stage}</Badge>
}

export function ScanPage() {
  const [asOf, setAsOf] = useState('')
  const [topN, setTopN] = useState('20')
  const [minScore, setMinScore] = useState('65')
  const [maxPerSector, setMaxPerSector] = useState('3')
  const [tickerList, setTickerList] = useState('')
  const [excludeList, setExcludeList] = useState('')
  const [ignoreRegime, setIgnoreRegime] = useState(false)
  const [relaxedMode, setRelaxedMode] = useState(false)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<ScanResult | null>(null)
  const [selected, setSelected] = useState<Candidate[]>([])

  const handleScan = async () => {
    setLoading(true)
    setError(null)
    try {
      const tickers = tickerList.trim()
        ? tickerList.split(/[\s,]+/).map(t => t.toUpperCase()).filter(Boolean)
        : undefined
      const exclude = excludeList.trim()
        ? excludeList.split(/[\s,]+/).map(t => t.toUpperCase()).filter(Boolean)
        : []

      const data = await api.scan({
        as_of: asOf || undefined,
        top_n: parseInt(topN) || 20,
        min_score: relaxedMode ? 0 : (parseInt(minScore) || 65),
        max_per_sector: parseInt(maxPerSector) || 3,
        tickers,
        exclude,
        request_id: `scan-${Date.now()}`,
        ignore_regime: ignoreRegime || relaxedMode,
        relaxed_mode: relaxedMode,
      })
      setResult(data)
    } catch (e: any) {
      setError(e.message || 'Scan failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <ContentLayout
      header={
        <Header
          variant="h1"
          description="Scan US equities for bullish setups using Minervini + Stine + Elder Weekly confluence."
          actions={
            <Button variant="primary" onClick={handleScan} loading={loading} disabled={loading}>
              {loading ? 'Scanning…' : 'Run Scan'}
            </Button>
          }
        >
          Bullish Ticker Scanner
        </Header>
      }
    >
      <SpaceBetween size="l">
        {/* Controls */}
        <Container header={<Header variant="h2">Scan Parameters</Header>}>
          <SpaceBetween size="m">
            <ColumnLayout columns={3}>
              <FormField label="As-of Date" description="YYYY-MM-DD, leave blank for latest">
                <Input value={asOf} onChange={e => setAsOf(e.detail.value)} placeholder="2026-06-27" />
              </FormField>
              <FormField label="Top N">
                <Input value={topN} onChange={e => setTopN(e.detail.value)} type="number" />
              </FormField>
              <FormField label="Min Score (0–100)" description={relaxedMode ? 'Overridden to 0 in Relaxed Mode' : ''}>
                <Input value={minScore} onChange={e => setMinScore(e.detail.value)} type="number" disabled={relaxedMode} />
              </FormField>
              <FormField label="Max Per Sector">
                <Input value={maxPerSector} onChange={e => setMaxPerSector(e.detail.value)} type="number" />
              </FormField>
              <FormField label="Ticker List" description="Comma/space separated. Leave blank for full universe.">
                <Textarea value={tickerList} onChange={e => setTickerList(e.detail.value)} placeholder="AAPL MSFT NVDA TSLA" rows={2} />
              </FormField>
              <FormField label="Exclude" description="Tickers to skip">
                <Textarea value={excludeList} onChange={e => setExcludeList(e.detail.value)} placeholder="GME AMC" rows={2} />
              </FormField>
            </ColumnLayout>
            <SpaceBetween size="s">
              <Checkbox checked={ignoreRegime} onChange={e => setIgnoreRegime(e.detail.checked)} disabled={relaxedMode}>
                Ignore Market Regime for testing (skip ×0.65 score penalty — regime still shown)
              </Checkbox>
              <Checkbox checked={relaxedMode} onChange={e => setRelaxedMode(e.detail.checked)}>
                <strong>🔬 Relaxed / Debug Mode</strong> — bypass hard filters, Stage 2 &amp; confluence gates.
                Returns ALL tickers ranked by score with failure reasons. Min Score forced to 0.
              </Checkbox>
            </SpaceBetween>
          </SpaceBetween>
        </Container>

        {error && <Alert type="error" header="Scan Error">{error}</Alert>}

        {relaxedMode && !loading && !result && (
          <Alert type="info" header="Relaxed Mode Active">
            All hard filters, Stage 2, and confluence requirements are bypassed.
            Every ticker will be scored and returned regardless of whether it passes gates.
            Failed gates are shown in the <strong>Failed Reason</strong> column.
          </Alert>
        )}

        {loading && (
          <Box textAlign="center" padding="xl">
            <Spinner size="large" />
            <Box variant="p" color="text-body-secondary" padding={{ top: 's' }}>
              Running pipeline across universe… this may take 60–120s on cold cache.
            </Box>
          </Box>
        )}

        {/* Summary */}
        {result && !loading && (
          <Container
            header={
              <Header
                variant="h2"
                description={`Scan ID: ${result.scan_id} · Config: ${result.config_hash}${relaxedMode ? ' · 🔬 RELAXED MODE' : ''}`}
                actions={<RegimeIndicator regime={result.market_regime} />}
              >
                Scan Results — {result.as_of}
              </Header>
            }
          >
            <ColumnLayout columns={4} borders="vertical">
              <div><Box variant="awsui-key-label">Universe</Box><Box variant="h2">{result.universe_size_after_liquidity}</Box></div>
              <div><Box variant="awsui-key-label">Passed All Gates</Box><Box variant="h2">{result.candidates_passing_all_gates}</Box></div>
              <div><Box variant="awsui-key-label">Returned</Box><Box variant="h2">{result.candidates_returned}</Box></div>
              <div><Box variant="awsui-key-label">Rejected</Box><Box variant="h2">{result.failed_tickers?.length ?? 0}</Box></div>
              <div><Box variant="awsui-key-label">SPY Close</Box><Box variant="h2">${result.spy_close.toFixed(2)}</Box></div>
              <div><Box variant="awsui-key-label">SPY EMA21</Box><Box variant="h2">${result.spy_ema21.toFixed(2)}</Box></div>
              <div><Box variant="awsui-key-label">Market Regime</Box><Box variant="h2">{result.market_regime === 'risk_on' ? '✅ Risk On' : '⚠️ Risk Off'}</Box></div>
              <div><Box variant="awsui-key-label">API Calls</Box><Box variant="h2">{result.api_calls_used}</Box></div>
            </ColumnLayout>
          </Container>
        )}

        {/* Results Table */}
        {result && !loading && (
          <Table
            header={
              <Header variant="h2" counter={`(${result.results.length})`}>
                {relaxedMode ? '🔬 All Tickers (Relaxed Mode — includes gate failures)' : 'Bullish Candidates'}
              </Header>
            }
            columnDefinitions={[
              { id: 'symbol', header: 'Symbol', cell: c => <strong>{c.symbol}</strong>, width: 90 },
              { id: 'signal', header: 'Signal', cell: c => <SignalBadge signal={c.signal} />, width: 80 },
              { id: 'final_score', header: 'Score', cell: c => <ScoreBar score={c.final_score} />, width: 160, sortingField: 'final_score' },
              { id: 'stage', header: 'Stage', cell: c => <StageBadge stage={c.stage} failedReason={c.failed_reason} />, width: 100 },
              {
                id: 'failed_reason', header: 'Failed Reason',
                cell: c => c.failed_reason
                  ? <span style={{ color: '#c0392b', fontSize: 12 }}>{c.failed_reason}</span>
                  : <StatusIndicator type="success">Passed</StatusIndicator>,
                width: 260,
              },
              { id: 'sector', header: 'Sector', cell: c => c.sector, width: 140 },
              {
                id: 'pattern', header: 'Pattern',
                cell: c => c.pattern ? `${c.pattern.name} ${c.pattern.confirmed ? '✓' : ''} (${(c.pattern.confidence * 100).toFixed(0)}%)` : '—',
                width: 150,
              },
              { id: 'rs_rank', header: 'RS Rank', cell: c => c.rs_rank.toFixed(0), width: 80 },
              { id: 'rvol', header: 'RVOL', cell: c => c.rvol_today.toFixed(2), width: 70 },
              { id: 'entry', header: 'Entry Zone', cell: c => `$${c.entry_zone[0].toFixed(2)} – $${c.entry_zone[1].toFixed(2)}`, width: 150 },
              { id: 'stop', header: 'Stop', cell: c => `$${c.stop.toFixed(2)}`, width: 80 },
              { id: 'risk_pct', header: 'Risk%', cell: c => `${c.risk_pct.toFixed(1)}%`, width: 70 },
              { id: 'target1', header: 'T1', cell: c => `$${c.target_1.toFixed(2)}`, width: 90 },
              { id: 'target2', header: 'T2', cell: c => `$${c.target_2.toFixed(2)}`, width: 90 },
              { id: 'pos_hint', header: 'Size%', cell: c => `${(c.position_size_hint_pct_account * 100).toFixed(1)}%`, width: 70 },
              { id: 'strategies', header: 'Strategies', cell: c => c.strategies_passing.join(', ') || '—', width: 200 },
              { id: 'chasing', header: 'Chase?', cell: c => c.chasing ? <StatusIndicator type="warning">Yes</StatusIndicator> : '—', width: 80 },
            ]}
            items={result.results}
            selectionType="single"
            selectedItems={selected}
            onSelectionChange={e => setSelected(e.detail.selectedItems)}
            sortingDisabled={false}
            resizableColumns
            stickyHeader
            empty={<Box textAlign="center">No candidates found. Try enabling Relaxed Mode or lowering Min Score.</Box>}
          />
        )}

        {/* Thesis panel for selected row */}
        {selected.length > 0 && (
          <Container header={<Header variant="h2">Thesis — {selected[0].symbol}</Header>}>
            <SpaceBetween size="m">
              <Box variant="p">{selected[0].thesis}</Box>
              {selected[0].failed_reason && (
                <Alert type="warning" header="Gates Failed (Relaxed Mode)">
                  {selected[0].failed_reason}
                </Alert>
              )}
              <ColumnLayout columns={3} borders="vertical">
                <div><Box variant="awsui-key-label">Minervini</Box><Box>{selected[0].minervini_pass_count}/10</Box></div>
                <div><Box variant="awsui-key-label">RMV15</Box><Box>{selected[0].rmv15.toFixed(1)}</Box></div>
                <div><Box variant="awsui-key-label">ATR(14)</Box><Box>${selected[0].atr_14.toFixed(2)}</Box></div>
                <div><Box variant="awsui-key-label">Extension Severity</Box><Box>{selected[0].extension_severity}</Box></div>
                <div><Box variant="awsui-key-label">Composite Score</Box><Box>{selected[0].composite_score.toFixed(1)}</Box></div>
                <div><Box variant="awsui-key-label">Stage</Box><Box>{selected[0].stage}</Box></div>
              </ColumnLayout>
            </SpaceBetween>
          </Container>
        )}

        {/* Rejected Tickers Table */}
        {result && !loading && result.failed_tickers && result.failed_tickers.length > 0 && (
          <ExpandableSection
            headerText={`Rejected Tickers (${result.failed_tickers.length})`}
            variant="container"
          >
            <Table
              header={<Header variant="h3">Rejected Tickers — Why Each Failed</Header>}
              columnDefinitions={[
                { id: 'symbol', header: 'Symbol', cell: (r: TickerRejection) => <strong>{r.symbol}</strong>, width: 90 },
                {
                  id: 'stage', header: 'Failed At',
                  cell: (r: TickerRejection) => {
                    const colors: Record<string, string> = {
                      hard_filter: 'red', stage2: 'red', confluence: 'blue',
                      trade_geometry: 'grey', score: 'grey', error: 'red',
                    }
                    return <Badge color={(colors[r.rejection_stage] as any) || 'grey'}>{r.rejection_stage}</Badge>
                  },
                  width: 130,
                },
                { id: 'reason', header: 'Reason', cell: (r: TickerRejection) => <span style={{ fontSize: 12 }}>{r.rejection_reason}</span>, width: 300 },
                {
                  id: 'composite', header: 'Composite',
                  cell: (r: TickerRejection) => r.composite_score != null ? <ScoreBar score={r.composite_score} /> : '—',
                  width: 130,
                },
                {
                  id: 'final', header: 'Final Score',
                  cell: (r: TickerRejection) => r.final_score != null ? r.final_score.toFixed(1) : '—',
                  width: 90,
                },
                {
                  id: 'minervini', header: 'Minervini',
                  cell: (r: TickerRejection) => r.minervini_pass_count != null ? `${r.minervini_pass_count}/10` : '—',
                  width: 90,
                },
                {
                  id: 'stine', header: 'Stine',
                  cell: (r: TickerRejection) => r.stine_pass == null ? '—' : r.stine_pass
                    ? <StatusIndicator type="success">Pass</StatusIndicator>
                    : <StatusIndicator type="error">Fail</StatusIndicator>,
                  width: 80,
                },
                {
                  id: 'elder', header: 'Elder',
                  cell: (r: TickerRejection) => r.elder_color
                    ? <Badge color={r.elder_color === 'GREEN' ? 'green' : r.elder_color === 'RED' ? 'red' : 'blue'}>{r.elder_color}</Badge>
                    : '—',
                  width: 80,
                },
                {
                  id: 'rs_rank', header: 'RS Rank',
                  cell: (r: TickerRejection) => r.rs_rank != null ? r.rs_rank.toFixed(0) : '—',
                  width: 80,
                },
                {
                  id: 'volume', header: 'Vol Score',
                  cell: (r: TickerRejection) => r.volume_subscore != null ? r.volume_subscore.toFixed(1) : '—',
                  width: 85,
                },
              ]}
              items={result.failed_tickers}
              sortingDisabled={false}
              resizableColumns
              stickyHeader
              empty={<Box textAlign="center">No rejected tickers.</Box>}
            />
          </ExpandableSection>
        )}
      </SpaceBetween>
    </ContentLayout>
  )
}
