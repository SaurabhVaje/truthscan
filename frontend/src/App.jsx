import { useState, useEffect, useRef, useCallback } from 'react'

const API_BASE = '/api'

const VERDICTS = {
  FAKE:       { color: '#ef4444', glow: 'rgba(239,68,68,0.22)',   bg: 'rgba(239,68,68,0.06)',   label: 'FAKE NEWS',   icon: '✕' },
  REAL:       { color: '#22c55e', glow: 'rgba(34,197,94,0.22)',   bg: 'rgba(34,197,94,0.06)',   label: 'CREDIBLE',    icon: '✓' },
  MISLEADING: { color: '#f59e0b', glow: 'rgba(245,158,11,0.22)', bg: 'rgba(245,158,11,0.06)', label: 'MISLEADING',  icon: '⚠' },
  UNVERIFIED: { color: '#a78bfa', glow: 'rgba(167,139,250,0.22)',bg: 'rgba(167,139,250,0.06)',label: 'UNVERIFIED',  icon: '?' },
}

const AGREEMENT_COLORS = {
  CONFIRMS:  { color: '#22c55e', bg: 'rgba(34,197,94,0.12)',   border: 'rgba(34,197,94,0.25)'  },
  RELATED:   { color: '#f59e0b', bg: 'rgba(245,158,11,0.10)', border: 'rgba(245,158,11,0.25)' },
  UNRELATED: { color: '#475569', bg: 'rgba(71,85,105,0.10)',   border: 'rgba(71,85,105,0.20)'  },
}

const SCAN_STEPS = [
  { icon: '🔍', text: 'Extracting key claims from text…'             },
  { icon: '🌐', text: 'Searching Google News — US edition…'          },
  { icon: '🇬🇧', text: 'Searching Google News — UK / Europe…'        },
  { icon: '🌏', text: 'Searching Google News — Asia / Pacific…'     },
  { icon: '📡', text: 'Querying GDELT global database (100+ nations)…'},
  { icon: '📰', text: 'Fetching 15+ international RSS feeds…'        },
  { icon: '🔢', text: 'Building TF-IDF similarity matrix…'           },
  { icon: '⚖️', text: 'Running agreement & verdict analysis…'        },
]

const EXAMPLES = [
  {
    label: 'Fake claim',
    text:  'BREAKING: Scientists CONFIRM drinking bleach cures cancer 100% — Big Pharma has been hiding this for decades!!! Share before they delete this!!!',
  },
  {
    label: 'Real news',
    text:  'NASA announced Thursday that the Perseverance rover has collected its 23rd rock sample on Mars, continuing its search for signs of ancient microbial life in a joint mission with the European Space Agency.',
  },
  {
    label: 'Misleading',
    text:  'Crime has risen 300% since new immigration policies — exclusive data shows shocking link between open borders and violence across major US cities.',
  },
]

const FONT_LINK = 'https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=Instrument+Sans:ital,wght@0,400;0,500;0,600;1,400&family=JetBrains+Mono:wght@400;500;600&display=swap'

const CSS = `
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #080b14; color: #c9cfe0; font-family: 'Instrument Sans', system-ui, sans-serif; min-height: 100vh; overflow-x: hidden; }
  ::-webkit-scrollbar { width: 5px; } ::-webkit-scrollbar-track { background: transparent; } ::-webkit-scrollbar-thumb { background: #1e2438; border-radius: 3px; }
  ::selection { background: rgba(239,68,68,0.3); }
  .mono { font-family: 'JetBrains Mono', monospace; }
  .display { font-family: 'Syne', sans-serif; }
  .grid-bg { position: fixed; inset: 0; z-index: 0; pointer-events: none;
    background-image: linear-gradient(rgba(255,255,255,0.013) 1px,transparent 1px), linear-gradient(90deg,rgba(255,255,255,0.013) 1px,transparent 1px);
    background-size: 52px 52px; }
  .blob { position: fixed; border-radius: 50%; filter: blur(80px); pointer-events: none; z-index: 0; opacity: 0.5; }
  @keyframes pulse-dot  { 0%,100%{opacity:1;transform:scale(1)} 50%{opacity:0.35;transform:scale(0.8)} }
  @keyframes spin        { to{transform:rotate(360deg)} }
  @keyframes fade-up     { from{opacity:0;transform:translateY(16px)} to{opacity:1;transform:translateY(0)} }
  @keyframes fade-right  { from{opacity:0;transform:translateX(20px)} to{opacity:1;transform:translateX(0)} }
  @keyframes bar-grow    { from{width:0} to{width:var(--w)} }
  @keyframes ticker      { from{transform:translateX(0)} to{transform:translateX(-50%)} }
  @keyframes count-up    { from{opacity:0;transform:scale(0.85)} to{opacity:1;transform:scale(1)} }
  .fade-up    { animation: fade-up    0.5s cubic-bezier(0.22,1,0.36,1) both; }
  .fade-right { animation: fade-right 0.5s cubic-bezier(0.22,1,0.36,1) both; }
  .count-up   { animation: count-up   0.6s cubic-bezier(0.22,1,0.36,1) both; }
  textarea { background: transparent; border: none; color: #c9cfe0; resize: vertical; font-family: 'Instrument Sans', sans-serif; font-size: 14.5px; line-height: 1.8; width: 100%; outline: none; }
  textarea::placeholder { color: #2a2f44; }
  button { cursor: pointer; border: none; outline: none; transition: all 0.18s; }
  button:disabled { cursor: not-allowed; }
  .btn-primary { background: linear-gradient(135deg,#ef4444 0%,#b91c1c 100%); color:#fff; padding:11px 30px; border-radius:10px; font-family:'Syne',sans-serif; font-weight:700; font-size:12px; letter-spacing:2px; box-shadow:0 4px 24px rgba(239,68,68,0.3); }
  .btn-primary:hover:not(:disabled) { transform:translateY(-1px); box-shadow:0 8px 32px rgba(239,68,68,0.4); }
  .btn-primary:disabled { opacity:0.4; box-shadow:none; }
  .btn-ghost { background:rgba(255,255,255,0.04); color:#6b7490; padding:9px 18px; border-radius:9px; border:1px solid rgba(255,255,255,0.07); font-size:12px; }
  .btn-ghost:hover { background:rgba(255,255,255,0.07); color:#9ca3c8; }
  .card { background:rgba(255,255,255,0.025); border:1px solid rgba(255,255,255,0.07); border-radius:16px; }
  .tab-bar { display:flex; gap:4px; background:rgba(255,255,255,0.025); border:1px solid rgba(255,255,255,0.06); border-radius:12px; padding:5px; }
  .tab { flex:1; padding:7px 10px; border-radius:8px; border:none; font-family:'JetBrains Mono',monospace; font-size:10px; letter-spacing:1.5px; color:#4a5068; background:transparent; transition:all 0.2s; }
  .tab.active { background:rgba(255,255,255,0.08); color:#e2e4f0; }
  .tab:hover:not(.active) { color:#9ca3c8; }
  .bar-track { height:4px; background:rgba(255,255,255,0.06); border-radius:2px; overflow:hidden; }
  .bar-fill  { height:100%; border-radius:2px; animation:bar-grow 1.1s cubic-bezier(0.22,1,0.36,1) both; }
  .chip { display:inline-flex; align-items:center; gap:6px; padding:3px 10px; border-radius:6px; font-family:'JetBrains Mono',monospace; font-size:9px; letter-spacing:1px; border:1px solid transparent; }
  .scan-row { display:flex; align-items:center; gap:12px; padding:6px 0; transition:opacity 0.3s; }
  .scan-overlay { position:absolute; top:0; left:0; right:0; height:2px; background:linear-gradient(90deg,transparent,#ef4444,transparent); animation:scan-line 1.8s ease-in-out infinite; }
  @keyframes scan-line { 0%{top:-2px} 100%{top:calc(100%+2px)} }
  .source-row { padding:13px 16px; border-bottom:1px solid rgba(255,255,255,0.04); display:flex; gap:12px; align-items:flex-start; }
  .source-row:last-child { border-bottom:none; }
  @media(max-width:900px){ .main-grid{ grid-template-columns:1fr !important; } }
`

function Label({ children, color = '#2e3450' }) {
  return <div className="mono" style={{ fontSize: 9, color, letterSpacing: '2.5px', marginBottom: 10 }}>{children}</div>
}

function StatBox({ label, value, unit = '', color = '#60a5fa', max = 100 }) {
  return (
    <div className="card" style={{ padding: '15px 16px' }}>
      <Label color="#2e3450">{label}</Label>
      <div className="mono" style={{ fontSize: 24, fontWeight: 600, color, lineHeight: 1, marginBottom: 10 }}>
        {value}<span style={{ fontSize: 10, opacity: 0.65 }}>{unit}</span>
      </div>
      <div className="bar-track">
        <div className="bar-fill" style={{ '--w': `${Math.min(100, Math.round((value / max) * 100))}%`, background: color }} />
      </div>
    </div>
  )
}

function AgreementBadge({ agreement }) {
  const ac = AGREEMENT_COLORS[agreement] ?? AGREEMENT_COLORS.UNRELATED
  return (
    <span className="chip" style={{ background: ac.bg, color: ac.color, borderColor: ac.border }}>
      {agreement}
    </span>
  )
}

function TierBadge({ tier }) {
  const colors = { 1: '#22c55e', 2: '#f59e0b', 3: '#6b7490' }
  return (
    <span className="chip" style={{ background: 'rgba(255,255,255,0.05)', color: colors[tier] ?? '#6b7490', borderColor: 'rgba(255,255,255,0.08)', fontSize: 8 }}>
      T{tier}
    </span>
  )
}

export default function App() {
  const [text, setText]         = useState('')
  const [result, setResult]     = useState(null)
  const [loading, setLoading]   = useState(false)
  const [error, setError]       = useState(null)
  const [scanStep, setScanStep] = useState(0)
  const [tab, setTab]           = useState('verdict')
  const [history, setHistory]   = useState([])
  const [totalScans, setTotal]  = useState(3214)
  const [revealed, setRevealed] = useState(false)
  const timerRef                = useRef(null)

  useEffect(() => {
    if (loading) {
      timerRef.current = setInterval(() => setScanStep(s => (s + 1) % SCAN_STEPS.length), 900)
    } else {
      clearInterval(timerRef.current)
      setScanStep(0)
    }
    return () => clearInterval(timerRef.current)
  }, [loading])

  const analyze = useCallback(async () => {
    if (!text.trim() || loading) return
    setLoading(true); setError(null); setResult(null); setRevealed(false); setTab('verdict')
    try {
      const res  = await fetch(`${API_BASE}/analyze`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Analysis failed')
      setResult(data)
      setTotal(n => n + 1)
      setHistory(prev => [{
        snippet:    text.slice(0, 60) + (text.length > 60 ? '…' : ''),
        verdict:    data.verdict,
        confidence: data.confidence,
        time:       new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      }, ...prev.slice(0, 5)])
      setTimeout(() => setRevealed(true), 60)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [text, loading])

  const v    = result ? (VERDICTS[result.verdict] ?? VERDICTS.UNVERIFIED) : null
  const ling = result?.linguistics ?? {}
  const agr  = result?.agreement_summary ?? {}

  return (
    <>
      <style>{CSS}</style>
      <link rel="stylesheet" href={FONT_LINK} />
      <div className="grid-bg" />
      <div className="blob" style={{ width: 600, height: 600, top: -200, left: -200, background: 'radial-gradient(circle,rgba(239,68,68,0.06),transparent)' }} />
      <div className="blob" style={{ width: 500, height: 500, bottom: -150, right: -100, background: 'radial-gradient(circle,rgba(59,130,246,0.05),transparent)' }} />

      <div style={{ position: 'relative', zIndex: 1 }}>

        {/* ── HEADER ── */}
        <header style={{ padding: '32px 40px 24px', borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
          <div style={{ maxWidth: 1280, margin: '0 auto', display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
                <div style={{ width: 7, height: 7, borderRadius: '50%', background: '#ef4444', boxShadow: '0 0 8px #ef4444', animation: 'pulse-dot 1.8s infinite' }} />
                <span className="mono" style={{ fontSize: 9, color: '#ef4444', letterSpacing: '3px' }}>LIVE GLOBAL SEARCH ENGINE</span>
              </div>
              <h1 className="display" style={{ fontSize: 'clamp(36px,6vw,62px)', fontWeight: 800, lineHeight: 0.95, background: 'linear-gradient(120deg,#ffffff 0%,#64748b 100%)', WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent', letterSpacing: '-1px' }}>
                Truth<span style={{ WebkitTextFillColor: '#ef4444', color: '#ef4444' }}>Scan</span>
              </h1>
              <p style={{ fontSize: 13, color: '#404868', marginTop: 8 }}>
                Searches Google News (8 countries) + GDELT (100+ nations) + 15 RSS feeds · Zero paid API
              </p>
            </div>
            <div style={{ display: 'flex', gap: 28, alignItems: 'flex-end' }}>
              {[
                { label: 'SCANS RUN',    value: totalScans.toLocaleString() },
                { label: 'COUNTRIES',    value: '100+' },
                { label: 'LIVE FEEDS',   value: '17' },
              ].map(s => (
                <div key={s.label} style={{ textAlign: 'right' }}>
                  <div className="mono" style={{ fontSize: 22, fontWeight: 600, color: '#e2e4f0', lineHeight: 1 }}>{s.value}</div>
                  <div className="mono" style={{ fontSize: 8, color: '#2d3248', letterSpacing: '2px', marginTop: 4 }}>{s.label}</div>
                </div>
              ))}
            </div>
          </div>
        </header>

        {/* ── TICKER ── */}
        <div style={{ overflow: 'hidden', whiteSpace: 'nowrap', borderTop: '1px solid rgba(255,255,255,0.04)', borderBottom: '1px solid rgba(255,255,255,0.04)', padding: '9px 0', background: 'rgba(239,68,68,0.02)' }}>
          <div className="mono" style={{ display: 'inline-flex', gap: 60, animation: 'ticker 40s linear infinite', fontSize: 10, color: '#2a2f44', letterSpacing: '2px' }}>
            {['✦ Google News US', '✦ Google News UK', '✦ Google News India', '✦ Google News Australia',
              '✦ Google News Canada', '✦ GDELT Global Database', '✦ BBC World', '✦ NPR', '✦ The Guardian',
              '✦ Al Jazeera', '✦ DW News', '✦ France24', '✦ Times of India', '✦ SCMP', '✦ CBC Canada',
              '✦ Google News US', '✦ Google News UK', '✦ Google News India', '✦ Google News Australia',
              '✦ Google News Canada', '✦ GDELT Global Database', '✦ BBC World', '✦ NPR', '✦ The Guardian',
            ].map((item, i) => <span key={i}>{item}</span>)}
          </div>
        </div>

        {/* ── MAIN GRID ── */}
        <main style={{ maxWidth: 1280, margin: '0 auto', padding: '36px 40px 60px' }}>
          <div className="main-grid" style={{ display: 'grid', gridTemplateColumns: result ? '1fr 1.2fr' : 'minmax(0,680px)', justifyContent: 'center', gap: 24, alignItems: 'start' }}>

            {/* ── LEFT ── */}
            <div>
              <div className="card" style={{ padding: 24, marginBottom: 16, position: 'relative', overflow: 'hidden' }}>
                {loading && <div className="scan-overlay" />}
                <Label>PASTE ARTICLE OR HEADLINE</Label>
                <textarea
                  value={text} onChange={e => setText(e.target.value)}
                  onKeyDown={e => { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') analyze() }}
                  rows={9} placeholder={"Paste a news headline, full article, or suspicious claim here…\n\nThe system will actively search worldwide for similar reporting.\nPress Ctrl+Enter to analyze."}
                />
                <div style={{ height: 1, background: 'rgba(255,255,255,0.05)', margin: '14px 0' }} />
                <div style={{ marginBottom: 16 }}>
                  <div className="mono" style={{ fontSize: 9, color: '#1e2438', letterSpacing: '2px', marginBottom: 8 }}>TRY AN EXAMPLE</div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7 }}>
                    {EXAMPLES.map((ex, i) => (
                      <button key={i} className="btn-ghost" style={{ fontSize: 11 }} onClick={() => setText(ex.text)}>{ex.label}</button>
                    ))}
                  </div>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span className="mono" style={{ fontSize: 10, color: '#1e2438' }}>
                    {text.length.toLocaleString()} chars · {text.split(/\s+/).filter(Boolean).length} words
                  </span>
                  <div style={{ display: 'flex', gap: 10 }}>
                    {(text || result) && !loading && (
                      <button className="btn-ghost" onClick={() => { setText(''); setResult(null); setError(null) }}>Clear</button>
                    )}
                    <button className="btn-primary" onClick={analyze} disabled={!text.trim() || loading}>
                      {loading ? 'SCANNING WORLD…' : 'ANALYZE →'}
                    </button>
                  </div>
                </div>
              </div>

              {/* Scan progress */}
              {loading && (
                <div className="card fade-up" style={{ padding: 20, marginBottom: 16, borderColor: 'rgba(239,68,68,0.15)', background: 'rgba(239,68,68,0.03)' }}>
                  <Label color="#5a1e1e">LIVE PIPELINE</Label>
                  {SCAN_STEPS.map((step, i) => (
                    <div key={step.text} className="scan-row" style={{ opacity: i === scanStep ? 1 : i < scanStep ? 0.3 : 0.08 }}>
                      <div style={{ width: 7, height: 7, borderRadius: '50%', flexShrink: 0, background: i < scanStep ? '#22c55e' : i === scanStep ? '#ef4444' : '#1e2438', boxShadow: i === scanStep ? '0 0 8px #ef4444' : 'none', transition: 'all 0.3s' }} />
                      <span style={{ fontSize: 12, color: i === scanStep ? '#e2e4f0' : '#5a6080' }}>{step.icon} {step.text}</span>
                      {i === scanStep && <div style={{ width: 12, height: 12, border: '2px solid rgba(239,68,68,0.3)', borderTopColor: '#ef4444', borderRadius: '50%', animation: 'spin 0.7s linear infinite', flexShrink: 0 }} />}
                    </div>
                  ))}
                </div>
              )}

              {error && (
                <div className="card fade-up" style={{ padding: '14px 18px', marginBottom: 16, borderColor: 'rgba(239,68,68,0.25)', background: 'rgba(239,68,68,0.06)', color: '#f87171', fontSize: 13 }}>
                  ⚠ {error}
                </div>
              )}

              {/* History */}
              {history.length > 0 && (
                <div style={{ marginTop: 20 }} className="fade-up">
                  <Label>RECENT SCANS</Label>
                  {history.map((h, i) => {
                    const hv = VERDICTS[h.verdict] ?? VERDICTS.UNVERIFIED
                    return (
                      <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 11, padding: '9px 14px', borderRadius: 10, marginBottom: 5, background: 'rgba(255,255,255,0.02)', border: '1px solid rgba(255,255,255,0.04)' }}>
                        <div style={{ width: 6, height: 6, borderRadius: '50%', background: hv.color, flexShrink: 0, boxShadow: `0 0 6px ${hv.color}` }} />
                        <span style={{ fontSize: 12, color: '#505878', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{h.snippet}</span>
                        <span className="mono" style={{ fontSize: 9, color: hv.color, flexShrink: 0 }}>{h.verdict}</span>
                        <span className="mono" style={{ fontSize: 9, color: '#242840', flexShrink: 0 }}>{h.time}</span>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>

            {/* ── RIGHT ── */}
            {result && v && (
              <div className="fade-right" style={{ opacity: revealed ? 1 : 0, transition: 'opacity 0.5s' }}>

                {/* Verdict hero */}
                <div style={{ background: v.bg, border: `1px solid ${v.color}30`, borderRadius: 18, padding: '24px 24px 20px', marginBottom: 14, position: 'relative', overflow: 'hidden' }}>
                  <div style={{ position: 'absolute', top: -60, right: -60, width: 200, height: 200, background: `radial-gradient(circle,${v.glow},transparent 65%)`, pointerEvents: 'none' }} />
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12, position: 'relative' }}>
                    <Label color={`${v.color}80`}>VERDICT</Label>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                      <span className="chip" style={{ background: 'rgba(34,197,94,0.12)', color: '#22c55e', borderColor: 'rgba(34,197,94,0.25)', fontSize: 9 }}>
                        {agr.confirms_count} CONFIRMS
                      </span>
                      <span className="chip" style={{ background: 'rgba(245,158,11,0.12)', color: '#f59e0b', borderColor: 'rgba(245,158,11,0.25)', fontSize: 9 }}>
                        {agr.related_count} RELATED
                      </span>
                    </div>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: 12, marginBottom: 10, position: 'relative' }}>
                    <div className="display count-up" style={{ fontSize: 'clamp(28px,4vw,44px)', fontWeight: 800, color: v.color, lineHeight: 1 }}>{v.label}</div>
                    <div className="mono" style={{ fontSize: 26, color: v.color, opacity: 0.6, paddingBottom: 2 }}>{v.icon}</div>
                  </div>
                  <p style={{ fontSize: 13, color: '#8890b8', lineHeight: 1.7, marginBottom: 18, position: 'relative' }}>{result.summary}</p>

                  {/* Search query used */}
                  <div style={{ background: 'rgba(255,255,255,0.04)', borderRadius: 8, padding: '8px 12px', marginBottom: 16, position: 'relative' }}>
                    <span className="mono" style={{ fontSize: 9, color: '#404868', letterSpacing: '1.5px' }}>SEARCHED FOR: </span>
                    <span className="mono" style={{ fontSize: 10, color: '#8890b8' }}>"{result.search_query_used}"</span>
                  </div>

                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 7 }}>
                    <span className="mono" style={{ fontSize: 9, color: '#3a4060', letterSpacing: '2px' }}>CONFIDENCE</span>
                    <span className="mono" style={{ fontSize: 15, color: v.color, fontWeight: 600 }}>{result.confidence}%</span>
                  </div>
                  <div className="bar-track" style={{ height: 5 }}>
                    <div className="bar-fill" style={{ '--w': `${result.confidence}%`, background: `linear-gradient(90deg,${v.color}60,${v.color})`, boxShadow: `0 0 10px ${v.color}60` }} />
                  </div>
                </div>

                {/* Agreement stats */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8, marginBottom: 14 }}>
                  {[
                    { label: 'TIER-1 CONFIRMS', value: agr.tier1_confirms ?? 0, color: '#22c55e' },
                    { label: 'ARTICLES SCANNED', value: result.articles_searched, color: '#60a5fa' },
                    { label: 'OUTLETS FOUND', value: result.sources_checked, color: '#a78bfa' },
                  ].map(s => (
                    <div key={s.label} className="card" style={{ padding: '13px 14px', textAlign: 'center' }}>
                      <div className="mono" style={{ fontSize: 22, fontWeight: 600, color: s.color, lineHeight: 1, marginBottom: 5 }}>{s.value}</div>
                      <div className="mono" style={{ fontSize: 8, color: '#2e3450', letterSpacing: '1.5px' }}>{s.label}</div>
                    </div>
                  ))}
                </div>

                {/* Tabs */}
                <div className="tab-bar" style={{ marginBottom: 14 }}>
                  {['verdict', 'world news', 'analysis', 'breakdown'].map(t => (
                    <button key={t} className={`tab${tab === t ? ' active' : ''}`} onClick={() => setTab(t)}>
                      {t.toUpperCase()}
                    </button>
                  ))}
                </div>

                {/* ── VERDICT TAB ── */}
                {tab === 'verdict' && (
                  <div className="fade-up">
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 14 }}>
                      <StatBox label="FACTUAL ACCURACY" value={result.factual_accuracy_score} unit="%" color="#22c55e" max={100} />
                      <StatBox label="WRITING QUALITY"  value={result.writing_quality_score}  unit="%" color="#60a5fa" max={100} />
                      <StatBox label="SENSATIONALISM"   value={ling.sensationalism_score ?? 0} unit="/10" color="#f59e0b" max={10} />
                      <StatBox label="CRED. SIGNALS"   value={ling.credibility_score ?? 0}    unit="/10" color="#a78bfa" max={10} />
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                      {result.red_flags?.length > 0 && (
                        <div className="card" style={{ padding: '15px 16px', borderColor: 'rgba(239,68,68,0.2)', background: 'rgba(239,68,68,0.04)' }}>
                          <Label color="#7f2020">⚠ RED FLAGS</Label>
                          {result.red_flags.slice(0, 5).map((f, i) => (
                            <div key={i} style={{ display: 'flex', gap: 8, marginBottom: 8, alignItems: 'flex-start' }}>
                              <span style={{ color: '#ef4444', fontSize: 11, flexShrink: 0, marginTop: 2 }}>×</span>
                              <span style={{ fontSize: 11.5, color: '#9098c0', lineHeight: 1.55 }}>{f}</span>
                            </div>
                          ))}
                        </div>
                      )}
                      {result.green_flags?.length > 0 && (
                        <div className="card" style={{ padding: '15px 16px', borderColor: 'rgba(34,197,94,0.2)', background: 'rgba(34,197,94,0.04)' }}>
                          <Label color="#14532d">✓ GREEN FLAGS</Label>
                          {result.green_flags.slice(0, 5).map((f, i) => (
                            <div key={i} style={{ display: 'flex', gap: 8, marginBottom: 8, alignItems: 'flex-start' }}>
                              <span style={{ color: '#22c55e', fontSize: 11, flexShrink: 0, marginTop: 2 }}>✓</span>
                              <span style={{ fontSize: 11.5, color: '#9098c0', lineHeight: 1.55 }}>{f}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Bias spectrum */}
                    <div className="card" style={{ marginTop: 12, padding: '16px 18px' }}>
                      <Label>POLITICAL BIAS SPECTRUM</Label>
                      <div style={{ position: 'relative', height: 6, borderRadius: 3, background: 'linear-gradient(90deg,#3b82f6,#8b5cf6 50%,#ef4444)', marginBottom: 8 }}>
                        <div style={{ position: 'absolute', top: '50%', left: `${((result.bias_score + 10) / 20) * 100}%`, transform: 'translate(-50%,-50%)', width: 14, height: 14, borderRadius: '50%', background: '#fff', border: '2px solid #a78bfa', boxShadow: '0 0 10px rgba(167,139,250,0.7)', transition: 'left 1.2s cubic-bezier(0.22,1,0.36,1)' }} />
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span className="mono" style={{ fontSize: 9, color: '#3b82f6' }}>LEFT</span>
                        <span className="mono" style={{ fontSize: 9, color: '#6b7280' }}>NEUTRAL</span>
                        <span className="mono" style={{ fontSize: 9, color: '#ef4444' }}>RIGHT</span>
                      </div>
                    </div>

                    {/* Sensationalism words */}
                    {ling.sensationalism_words?.length > 0 && (
                      <div className="card" style={{ marginTop: 12, padding: '14px 16px' }}>
                        <Label>SENSATIONALISM TRIGGERS</Label>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                          {ling.sensationalism_words.map((w, i) => (
                            <span key={i} className="chip" style={{ background: 'rgba(239,68,68,0.1)', color: '#f87171', borderColor: 'rgba(239,68,68,0.2)', fontSize: 10 }}>{w}</span>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* v6 signal badges */}
                    {(ling.exaggeration_count > 0 || ling.anonymous_source_count > 0 || ling.conspiracy_journalism > 0 || ling.specific_claim_count > 0) && (
                      <div className="card" style={{ marginTop: 12, padding: '14px 16px' }}>
                        <Label>V6 SIGNAL DETECTORS</Label>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                          {ling.exaggeration_count > 0 && (
                            <div className="chip" style={{ background:'rgba(239,68,68,0.1)', color:'#f87171', borderColor:'rgba(239,68,68,0.2)', fontSize:10 }}>
                              ⚡ {ling.exaggeration_count} exaggeration marker{ling.exaggeration_count>1?'s':''}
                            </div>
                          )}
                          {ling.anonymous_source_count > 0 && (
                            <div className="chip" style={{ background:'rgba(245,158,11,0.1)', color:'#f59e0b', borderColor:'rgba(245,158,11,0.2)', fontSize:10 }}>
                              👤 {ling.anonymous_source_count} anonymous source{ling.anonymous_source_count>1?'s':''}
                            </div>
                          )}
                          {ling.specific_claim_count > 0 && (
                            <div className="chip" style={{ background:'rgba(167,139,250,0.1)', color:'#a78bfa', borderColor:'rgba(167,139,250,0.2)', fontSize:10 }}>
                              📊 {ling.specific_claim_count} specific unverified claim{ling.specific_claim_count>1?'s':''}
                            </div>
                          )}
                          {ling.conspiracy_journalism > 0 && (
                            <div className="chip" style={{ background:'rgba(239,68,68,0.15)', color:'#ef4444', borderColor:'rgba(239,68,68,0.3)', fontSize:10 }}>
                              🚨 {ling.conspiracy_journalism} conspiracy-journalism marker{ling.conspiracy_journalism>1?'s':''}
                            </div>
                          )}
                        </div>
                        <p style={{ fontSize:10, color:'#2e3450', marginTop:8, lineHeight:1.6 }}>
                          These v6 signals gate the verdict — a well-written text with anonymous sources and unverified specific claims cannot reach REAL without world confirmation.
                        </p>
                      </div>
                    )}
                  </div>
                )}

                {/* ── WORLD NEWS TAB ── */}
                {tab === 'world news' && (
                  <div className="fade-up">

                    {/* Contradiction alert */}
                    {result.contradiction_analysis?.contradiction_score > 0 && (
                      <div className="card" style={{ padding: '15px 18px', marginBottom: 12, borderColor: 'rgba(239,68,68,0.35)', background: 'rgba(239,68,68,0.07)' }}>
                        <Label color="#7f2020">⚡ CLAIM CONTRADICTION DETECTED</Label>
                        <p style={{ fontSize: 12.5, color: '#f87171', lineHeight: 1.7, marginBottom: 10 }}>
                          <strong>{result.contradiction_analysis.contradiction_score}</strong> real source(s) report the <strong>OPPOSITE</strong> of what this text claims
                          ({Math.round((result.contradiction_analysis.contradiction_ratio ?? 0) * 100)}% contradiction rate).
                          The topic exists in real news but the claim direction conflicts with verified reporting.
                        </p>
                        {result.contradiction_analysis.contradiction_articles?.map((art, i) => (
                          <div key={i} style={{ display: 'flex', gap: 10, padding: '7px 0', borderTop: '1px solid rgba(239,68,68,0.15)', alignItems: 'flex-start' }}>
                            <span style={{ color: '#ef4444', flexShrink: 0, fontSize: 14, marginTop: 1 }}>↔</span>
                            <div>
                              <a href={art.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 12, color: '#fca5a5', textDecoration: 'none', display: 'block', lineHeight: 1.4 }}>{art.title}</a>
                              <span className="mono" style={{ fontSize: 9, color: '#7f2020' }}>{art.outlet}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Claim direction chips */}
                    {((result.input_claim_direction?.positive_poles?.length ?? 0) + (result.input_claim_direction?.negative_poles?.length ?? 0)) > 0 && (
                      <div className="card" style={{ padding: '13px 16px', marginBottom: 12, borderColor: 'rgba(167,139,250,0.2)', background: 'rgba(167,139,250,0.04)' }}>
                        <Label color="#3d2a6e">CLAIM DIRECTION DETECTED IN YOUR TEXT</Label>
                        <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap', marginBottom: 8 }}>
                          {result.input_claim_direction.positive_poles?.slice(0,6).map((w,i) => (
                            <span key={i} className="chip" style={{ background: 'rgba(34,197,94,0.1)', color: '#22c55e', borderColor: 'rgba(34,197,94,0.2)' }}>+{w}</span>
                          ))}
                          {result.input_claim_direction.negative_poles?.slice(0,6).map((w,i) => (
                            <span key={i} className="chip" style={{ background: 'rgba(239,68,68,0.1)', color: '#ef4444', borderColor: 'rgba(239,68,68,0.2)' }}>−{w}</span>
                          ))}
                          {result.input_claim_direction.absolutist_language?.map((w,i) => (
                            <span key={i} className="chip" style={{ background: 'rgba(245,158,11,0.1)', color: '#f59e0b', borderColor: 'rgba(245,158,11,0.2)' }}>⚠ {w}</span>
                          ))}
                        </div>
                        <p style={{ fontSize: 11, color: '#404868' }}>These directional words are cross-checked against found articles. If sources use opposite words, a contradiction is flagged.</p>
                      </div>
                    )}

                    {/* Search summary */}
                    <div className="card" style={{ padding: '14px 18px', marginBottom: 12, borderColor: 'rgba(96,165,250,0.2)', background: 'rgba(96,165,250,0.04)' }}>
                      <Label color="#1e3a5f">SEARCH SUMMARY</Label>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '7px 20px' }}>
                        {[
                          ['Query used',       `"${result.search_query_used}"`],
                          ['Google News hits', result.gnews_found],
                          ['GDELT hits',       result.gdelt_found],
                          ['RSS baseline',     result.static_found],
                          ['Tier-1 confirms',  agr.tier1_confirms],
                          ['Confirming outlets', (agr.confirming_outlets ?? []).slice(0,3).join(', ') || 'none'],
                        ].map(([k, val]) => (
                          <div key={k} style={{ display: 'flex', justifyContent: 'space-between', padding: '5px 0', borderBottom: '1px solid rgba(255,255,255,0.03)', gridColumn: k === 'Confirming outlets' || k === 'Query used' ? 'span 2' : 'auto' }}>
                            <span style={{ fontSize: 11, color: '#505878' }}>{k}</span>
                            <span className="mono" style={{ fontSize: 11, color: '#8890b8', maxWidth: '60%', textAlign: 'right', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{val}</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Matched articles */}
                    <div className="card" style={{ overflow: 'hidden', marginBottom: 12 }}>
                      <div style={{ padding: '13px 18px', borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                        <Label>MATCHING ARTICLES FOUND WORLDWIDE</Label>
                        <p style={{ fontSize: 11, color: '#404868' }}>Ranked by TF-IDF cosine similarity · T1=Tier-1 outlet</p>
                      </div>
                      {result.top_matches?.length > 0 ? result.top_matches.map((src, i) => {
                        const simPct = Math.round(src.similarity * 1000) / 10
                        return (
                          <div key={i} className="source-row">
                            <div style={{ flexShrink: 0, display: 'flex', flexDirection: 'column', gap: 4, paddingTop: 2 }}>
                              <AgreementBadge agreement={src.agreement} />
                              <TierBadge tier={src.tier} />
                            </div>
                            <div style={{ flex: 1, minWidth: 0 }}>
                              <a href={src.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 12.5, color: '#b0b8d8', textDecoration: 'none', display: 'block', marginBottom: 4, lineHeight: 1.45 }}>
                                {src.title}
                              </a>
                              <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
                                <span className="mono" style={{ fontSize: 9, color: '#404868' }}>{src.outlet}</span>
                                <span className="mono" style={{ fontSize: 9, color: '#2d3350' }}>{src.source}</span>
                                {src.published && <span className="mono" style={{ fontSize: 9, color: '#2d3350' }}>{src.published?.slice(0, 16)}</span>}
                                <span className="mono" style={{ fontSize: 9, color: '#3a6060' }}>sim {simPct}%</span>
                              </div>
                            </div>
                          </div>
                        )
                      }) : (
                        <div style={{ padding: '28px 20px', textAlign: 'center', color: '#404868', fontSize: 13 }}>
                          No matching articles found in worldwide search.
                        </div>
                      )}
                    </div>

                    <div className="card" style={{ padding: '13px 16px', borderColor: 'rgba(245,158,11,0.12)', background: 'rgba(245,158,11,0.03)' }}>
                      <p style={{ fontSize: 11, color: '#8890b8', lineHeight: 1.7 }}>
                        <span style={{ color: '#f59e0b' }}>ℹ Methodology: </span>
                        TruthScan extracts key terms from your text, then searches Google News across 8 country editions and GDELT (which monitors 100+ countries). Each found article is vectorized with TF-IDF and compared to your input. CONFIRMS = similarity above threshold for that outlet's tier.
                      </p>
                    </div>
                  </div>
                )}

                {/* ── ANALYSIS TAB ── */}
                {tab === 'analysis' && (
                  <div className="fade-up">
                    <div className="card" style={{ padding: '17px 20px', marginBottom: 12 }}>
                      <Label>HEADLINE & STYLE ANALYSIS</Label>
                      <p style={{ fontSize: 13, color: '#9098c0', lineHeight: 1.8 }}>{result.headline_analysis}</p>
                    </div>
                    <div className="card" style={{ padding: '17px 20px', marginBottom: 12 }}>
                      <Label>CONTENT & GLOBAL COMPARISON</Label>
                      <p style={{ fontSize: 13, color: '#9098c0', lineHeight: 1.8 }}>{result.content_analysis}</p>
                    </div>
                    <div className="card" style={{ padding: '16px 18px' }}>
                      <Label>LINGUISTIC METRICS</Label>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '7px 20px' }}>
                        {[
                          ['Word Count',         ling.word_count],
                          ['Caps Ratio',         `${((ling.caps_ratio ?? 0) * 100).toFixed(1)}%`],
                          ['Exclamations',       ling.exclamations],
                          ['Citation Signals',   ling.citation_signals],
                          ['Named Entities',     ling.named_entities],
                          ['Avg Sentence Len',   ling.avg_sentence_length],
                          ['Lexical Diversity',  ling.lexical_diversity],
                          ['Conspiracy Markers', ling.conspiracy_markers],
                          ['Clickbait Signals',  ling.clickbait_signals],
                          ['Peak Similarity',    result.max_corpus_similarity],
                        ].map(([k, val]) => (
                          <div key={k} style={{ display: 'flex', justifyContent: 'space-between', padding: '5px 0', borderBottom: '1px solid rgba(255,255,255,0.03)' }}>
                            <span style={{ fontSize: 11, color: '#505878' }}>{k}</span>
                            <span className="mono" style={{ fontSize: 11, color: '#8890b8' }}>{val ?? '—'}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                {/* ── BREAKDOWN TAB ── */}
                {tab === 'breakdown' && (
                  <div className="fade-up">
                    <div className="card" style={{ padding: '18px 20px', marginBottom: 12 }}>
                      <Label>VERDICT COMPONENT SCORES (max 100)</Label>
                      <p style={{ fontSize: 11, color: '#404868', marginBottom: 16 }}>Primary signal is world news agreement — how many credible outlets say the same thing.</p>
                      {/* World Gate Badge */}
                    {result.score_breakdown?.world_gate && (
                      <div style={{ display:'flex', alignItems:'center', gap:10, padding:'10px 14px', borderRadius:10, marginBottom:16,
                        background: result.score_breakdown.world_gate==='STRONG' ? 'rgba(34,197,94,0.1)' : result.score_breakdown.world_gate==='SINGLE' ? 'rgba(96,165,250,0.1)' : result.score_breakdown.world_gate==='RELATED' ? 'rgba(245,158,11,0.1)' : 'rgba(239,68,68,0.08)',
                        border: result.score_breakdown.world_gate==='STRONG' ? '1px solid rgba(34,197,94,0.25)' : result.score_breakdown.world_gate==='SINGLE' ? '1px solid rgba(96,165,250,0.25)' : result.score_breakdown.world_gate==='RELATED' ? '1px solid rgba(245,158,11,0.25)' : '1px solid rgba(239,68,68,0.2)',
                      }}>
                        <span className="mono" style={{ fontSize:10, letterSpacing:'2px', color:'#6b7490' }}>WORLD GATE:</span>
                        <span className="mono" style={{ fontSize:13, fontWeight:600,
                          color: result.score_breakdown.world_gate==='STRONG'?'#22c55e':result.score_breakdown.world_gate==='SINGLE'?'#60a5fa':result.score_breakdown.world_gate==='RELATED'?'#f59e0b':'#ef4444'
                        }}>{result.score_breakdown.world_gate}</span>
                        <span style={{ fontSize:11, color:'#505878' }}>
                          {result.score_breakdown.world_gate==='STRONG' && '2+ Tier-1 outlets confirmed → REAL eligible'}
                          {result.score_breakdown.world_gate==='SINGLE' && '1 Tier-1 outlet confirmed → REAL possible'}
                          {result.score_breakdown.world_gate==='WEAK'   && 'Non-T1 confirms only → limited credibility'}
                          {result.score_breakdown.world_gate==='RELATED'&& 'Topic found, claim unconfirmed → max UNVERIFIED'}
                          {result.score_breakdown.world_gate==='NONE'   && 'No world coverage found → cannot be REAL'}
                        </span>
                      </div>
                    )}

                    {result.score_breakdown && Object.entries({
                        'Linguistic Quality (max 25)': [result.score_breakdown.ling_quality, 25, '#60a5fa'],
                        'Writing Structure (max 12)': [result.score_breakdown.structure, 12, '#34d399'],
                        'Caps/Punct Quality (max 5)': [result.score_breakdown.caps_abuse, 5, '#fb923c'],
                        'Source Diversity (max 3)': [result.score_breakdown.source_diversity, 3, '#e879f9'],
                      }).filter(([,v]) => v?.[0] != null).map(([label, [val, max, col]]) => (
                        <div key={label} style={{ marginBottom: 14 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 5 }}>
                            <span style={{ fontSize: 11, color: '#6b7490' }}>{label}</span>
                            <span className="mono" style={{ fontSize: 11, color: col }}>{val} / {max}</span>
                          </div>
                          <div className="bar-track">
                            <div className="bar-fill" style={{ '--w': `${Math.round((val / max) * 100)}%`, background: col }} />
                          </div>
                        </div>
                      ))}
                      <div style={{ borderTop: '1px solid rgba(255,255,255,0.06)', marginTop: 14, paddingTop: 14, display: 'flex', justifyContent: 'space-between' }}>
                        <span className="mono" style={{ fontSize: 11, color: '#6b7490' }}>TOTAL</span>
                        <span className="mono" style={{ fontSize: 16, color: v.color, fontWeight: 600 }}>{result.score_breakdown.total} / 100</span>
                      </div>
                    </div>
                    {/* Override rules panel */}
                    {result.override_rules && Object.entries(result.override_rules).some(([k,v]) => v && k !== 'world_gate') && (
                      <div className="card" style={{ padding: '15px 18px', marginBottom: 12, borderColor: 'rgba(239,68,68,0.3)', background: 'rgba(239,68,68,0.05)' }}>
                        <Label color="#7f2020">🚨 DECISION SIGNALS TRIGGERED</Label>
                        <p style={{ fontSize: 11, color: '#f87171', marginBottom: 10 }}>These signals influenced the final verdict:</p>
                        {Object.entries(result.override_rules).filter(([k,v]) => v && k !== 'world_gate').map(([k,]) => {
                          const labels = {
                            hard_fake_language: 'Extreme sensationalism + zero citations + exclamations',
                            hard_conspiracy: 'Conspiracy language markers detected',
                            hard_contradiction: 'Real sources report opposite of this claim',
                            mild_contradiction: 'Some sources partially contradict this claim',
                            is_exaggerated: 'Extreme-outcome language on a real but milder story',
                            has_specific_claims: 'Specific unverified claims (dates, %, thresholds)',
                            has_anonymous_sources: 'Anonymous sources only — not independently verifiable',
                            conspiracy_journalism: 'Conspiracy content dressed as journalism style',
                          }
                          return (
                            <div key={k} style={{ display:'flex', gap:8, marginBottom:7, alignItems:'flex-start' }}>
                              <span style={{ color:'#ef4444', fontSize:12, flexShrink:0, marginTop:1 }}>⚡</span>
                              <div>
                                <div className="mono" style={{ fontSize:9, color:'#fca5a5', letterSpacing:'1px', marginBottom:2 }}>{k.replace(/_/g,' ').toUpperCase()}</div>
                                <div style={{ fontSize:11, color:'#7080a8' }}>{labels[k] || k}</div>
                              </div>
                            </div>
                          )
                        })}
                      </div>
                    )}

                    <div className="card" style={{ padding: '14px 18px' }}>
                      <Label>ENGINE METADATA</Label>
                      {[
                        ['Engine',          'TruthScan v6 — Gate Architecture'],
                        ['Analyzed At',     result.analyzed_at?.replace('T',' ').slice(0,19) + ' UTC'],
                        ['GNews articles',  result.gnews_found],
                        ['GDELT articles',  result.gdelt_found],
                        ['RSS articles',    result.static_found],
                        ['Total searched',  result.articles_searched],
                        ['Unique outlets',  result.sources_checked],
                      ].map(([k, val]) => (
                        <div key={k} style={{ display: 'flex', justifyContent: 'space-between', padding: '5px 0', borderBottom: '1px solid rgba(255,255,255,0.03)' }}>
                          <span style={{ fontSize: 11, color: '#505878' }}>{k}</span>
                          <span className="mono" style={{ fontSize: 11, color: '#8890b8' }}>{val}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="mono" style={{ fontSize: 9, color: '#1e2438', textAlign: 'right', marginTop: 10 }}>
                  {result.analyzed_at?.replace('T', ' ').slice(0, 19)} UTC · {result.engine}
                </div>
              </div>
            )}
          </div>
        </main>

        <footer style={{ borderTop: '1px solid rgba(255,255,255,0.04)', padding: '18px 40px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <span className="mono" style={{ fontSize: 9, color: '#1e2438' }}>TRUTHSCAN v6.0 · GATE ARCHITECTURE · ACTIVE GLOBAL SEARCH · ZERO API</span>
          <span className="mono" style={{ fontSize: 9, color: '#1e2438' }}>CTRL+ENTER TO SCAN</span>
        </footer>
      </div>
    </>
  )
}
