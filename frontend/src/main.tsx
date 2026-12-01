import { StrictMode, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { formatDate, quotes, reportDates, type Quote } from './data';
import { readApi, type QuoteHistory, type StoredQuote } from './api';
import './styles.css';

const tabs = ['Overview', 'Quote database', 'Reports', 'Run logs'] as const;
type Tab = typeof tabs[number];
const categories = [...new Set(quotes.map((quote) => quote.category))].sort();
const verified = quotes.filter((quote) => quote.status === 'Verified');

function downloadReport(name: string, markdown: string) {
  const file = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
  const href = URL.createObjectURL(file);
  const link = document.createElement('a');
  link.href = href;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(href), 1000);
}

function Activity() {
  const dates = Array.from({ length: 14 }, (_, index) => `2026-11-${16 + index}`);
  return (
    <section className="card activity" aria-labelledby="activity-title">
      <div className="card-heading">
        <div><h2 id="activity-title">Quote activity</h2><p>Captured passages by publication date</p></div>
        <span className="date-badge">14 days</span>
      </div>
      <div className="plot" role="list" aria-label="Daily quote totals, 16 to 29 November">
        {dates.map((date, index) => {
          const daily = quotes.filter((quote) => quote.date === date);
          const bbc = daily.filter((quote) => quote.source === 'BBC').length;
          const reuters = daily.length - bbc;
          return (
            <div className="plot-day" role="listitem" key={date} title={`${formatDate(date)}: BBC ${bbc}, Reuters ${reuters}`}>
              <span className="sr-only">{formatDate(date)}: BBC {bbc}, Reuters {reuters}</span>
              <div className="bar-stack" aria-hidden="true" style={{ animationDelay: `${index * 25}ms` }}>
                {bbc > 0 && <span className="bar bbc" style={{ height: `${bbc * 48}px` }} />}
                {reuters > 0 && <span className="bar reuters" style={{ height: `${reuters * 48}px` }} />}
                {daily.length === 0 && <span className="bar zero" />}
              </div>
              <span className="plot-date" aria-hidden="true">{index % 2 === 0 || index === 13 ? 16 + index : ''}</span>
            </div>
          );
        })}
      </div>
      <div className="legend"><span><i className="swatch bbc" /> BBC</span><span><i className="swatch reuters" /> Reuters</span><span className="legend-month">November 2026</span></div>
    </section>
  );
}

function SourcePanel() {
  return <section className="card sources">
    <h2>Source coverage</h2><p>Offline ingestion checks</p>
    {(['BBC', 'Reuters'] as const).map((source) => <div className="source-row" key={source}>
      <div className={`source-mark ${source.toLowerCase()}`}>{source === 'BBC' ? 'B' : 'R'}</div>
      <div><strong>{source}</strong><small>{source === 'BBC' ? 'Saved page checked' : 'Synthetic fixture checked'}</small></div>
      <span className="source-count">{quotes.filter((quote) => quote.source === source).length}</span>
    </div>)}
    <div className="source-note"><strong>Live access pending</strong><span>Coverage shown here is synthetic.</span></div>
  </section>;
}

function QuoteTable({ onSelect, full, items = quotes }: {
  onSelect: (quote: Quote) => void;
  full: boolean;
  items?: Quote[];
}) {
  const [query, setQuery] = useState('');
  const [source, setSource] = useState('');
  const [category, setCategory] = useState('');
  const [status, setStatus] = useState('');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const sources = [...new Set(items.map((quote) => quote.source))].sort();
  const itemCategories = [...new Set(items.map((quote) => quote.category))].sort();
  const matches = items.filter((quote) =>
    (!source || quote.source === source) && (!category || quote.category === category) &&
    (!status || quote.status === status) && (!fromDate || quote.date >= fromDate) &&
    (!toDate || quote.date <= toDate) &&
    `${quote.text} ${quote.article}`.toLowerCase().includes(query.trim().toLowerCase())
  );
  const visible = full ? matches : matches.slice(0, 4);
  return <section className="card quote-card" aria-labelledby="quote-title">
    <div className="card-heading">
      <div><h2 id="quote-title">{full ? 'Quote database' : 'Latest quotes'}</h2><p>{full ? 'Filters apply to the current page of stored quotes.' : 'Inspect sample wording and source records.'}</p></div>
      <span className="date-badge" aria-live="polite">{visible.length} of {matches.length}</span>
    </div>
    {full && <div className="filters">
      <label className="search-label">Search quotes<input type="search" placeholder="Search wording or article" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
      <label>Source<select value={source} onChange={(event) => setSource(event.target.value)}><option value="">All sources</option>{sources.map((item) => <option key={item}>{item}</option>)}</select></label>
      <label>Category<select value={category} onChange={(event) => setCategory(event.target.value)}><option value="">All categories</option>{itemCategories.map((item) => <option key={item}>{item}</option>)}</select></label>
      <label>Status<select value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All statuses</option><option>Verified</option><option>Superseded</option></select></label>
      <label>From date<input type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} /></label>
      <label>To date<input type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} /></label>
    </div>}
    {visible.length ? <div className="table-scroll" tabIndex={0} aria-label="Quote results">
      <table><thead><tr><th scope="col">Passage</th><th scope="col">Source</th><th scope="col">Published</th><th scope="col">Status</th></tr></thead>
        <tbody>{visible.map((quote) => <tr key={quote.id}>
          <td><button className="quote-link" onClick={() => onSelect(quote)}>{quote.stored ? quote.text : `“${quote.text}”`}</button><small>{quote.category}</small></td>
          <td>{quote.source}</td><td>{formatDate(quote.date)}</td><td><Status value={quote.status} /></td>
        </tr>)}</tbody>
      </table>
    </div> : <p className="empty">No quotes match these filters.</p>}
  </section>;
}

type QuotePage = { items: StoredQuote[]; next_offset: number | null };
const quotePageSize = 25;
type LoadState<T> =
  | { status: 'loading' | 'error' }
  | { status: 'ready'; data: T };

function StoredQuotes({ onSelect }: { onSelect: (quote: Quote) => void }) {
  const [offset, setOffset] = useState(0);
  const [retry, setRetry] = useState(0);
  const [page, setPage] = useState<LoadState<QuotePage>>({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    readApi<QuotePage>(`quotes?limit=${quotePageSize}&offset=${offset}`, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setPage({ status: 'ready', data }); })
      .catch(() => { if (!controller.signal.aborted) setPage({ status: 'error' }); });
    return () => controller.abort();
  }, [offset, retry]);

  function load(next: number) {
    setPage({ status: 'loading' });
    if (next === offset) setRetry((value) => value + 1);
    else setOffset(next);
  }

  if (page.status !== 'ready') return <section className="card">
    {page.status === 'loading' ? <p role="status">Loading stored quotes…</p> : <>
      <p role="alert">Couldn’t reach the quote API. Start the local API and try again.</p>
      <button className="secondary" onClick={() => load(offset)}>Retry</button>
    </>}
  </section>;
  const { items, next_offset: next } = page.data;
  if (!items.length && offset === 0) return <section className="card"><p>No verified quotes are stored yet.</p></section>;
  const entries: Quote[] = items.map((item) => ({
    id: item.quote_id,
    text: item.text,
    source: item.source_name,
    date: new Date(item.published_at).toISOString().slice(0, 10),
    category: item.category ?? 'Uncategorised',
    article: item.headline,
    status: item.superseded ? 'Superseded' : 'Verified',
    stored: true,
  }));
  return <>
    <QuoteTable items={entries} onSelect={onSelect} full />
    <div className="pagination">
      {offset > 0 && <button className="secondary" onClick={() => load(Math.max(0, offset - quotePageSize))}>Previous page</button>}
      {next !== null && <button className="secondary" onClick={() => load(next)}>Next page</button>}
    </div>
  </>;
}

function Status({ value }: { value: string }) {
  return <span className={`status ${value.toLowerCase()}`}>{value}</span>;
}

function useDashboardData<T>(path: string) {
  const [state, setState] = useState<LoadState<T>>({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    readApi<T>(path, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setState({ status: 'ready', data }); })
      .catch(() => { if (!controller.signal.aborted) setState({ status: 'error' }); });
    return () => controller.abort();
  }, [path]);
  return state;
}

function ReportPreview({ name }: { name: string }) {
  const report = useDashboardData<{ name: string; markdown: string }>(`reports/${encodeURIComponent(name)}`);
  if (report.status !== 'ready') return report.status === 'loading'
    ? <p role="status">Loading report…</p>
    : <p role="alert">Couldn’t load this report.</p>;
  return <>
    <div className="report-actions"><button className="primary" onClick={() => downloadReport(report.data.name, report.data.markdown)}>Download Markdown</button></div>
    <pre className="markdown-preview" tabIndex={0} aria-label="Markdown report">{report.data.markdown}</pre>
  </>;
}

function Reports() {
  const files = useDashboardData<{ items: string[] }>('reports');
  const [selection, setSelection] = useState('');
  if (files.status !== 'ready') return <section className="card">
    {files.status === 'loading' ? <p role="status">Loading reports…</p> : <p role="alert">Couldn’t reach the Reports API.</p>}
  </section>;
  const name = selection || files.data.items[0];
  return <section className="card report-card">
    <h2>Rolling 14-day reports</h2>
    {name ? <>
      <div className="filters"><label>Report file<select value={name} onChange={(event) => setSelection(event.target.value)}>
        {files.data.items.map((file) => <option key={file}>{file}</option>)}
      </select></label></div>
      <ReportPreview key={name} name={name} />
    </> : <p>No Markdown reports are available yet.</p>}
  </section>;
}

type ProcessingRun = {
  id: number;
  started_at: string;
  finished_at: string | null;
  status: string;
  events: { stage: string; outcome: string }[];
};

function RunLogs() {
  const runs = useDashboardData<{ items: ProcessingRun[] }>('runs');
  return <section className="card quote-card"><div className="card-heading"><div><h2>Processing runs</h2><p>Recent processing runs and recorded audit events.</p></div></div>
    {runs.status === 'ready' ? runs.data.items.length ? <div className="table-scroll" tabIndex={0} aria-label="Processing runs"><table>
      <thead><tr><th scope="col">Run</th><th scope="col">Started (UTC)</th><th scope="col">Recorded events</th><th scope="col">Status</th></tr></thead>
      <tbody>{runs.data.items.map((run) => <tr key={run.id}><td><strong>Run {run.id}</strong></td><td>{new Date(run.started_at).toISOString()}</td>
        <td>{run.events.length ? <ul className="run-events">{run.events.map((event, index) => <li key={index}>{event.stage.replaceAll('_', ' ')} · {event.outcome}</li>)}</ul> : 'None recorded'}</td>
        <td><Status value={run.status} /></td></tr>)}</tbody>
    </table></div> : <p>No processing runs are stored yet.</p> : runs.status === 'loading' ? <p role="status">Loading processing runs…</p> : <p role="alert">Couldn’t reach the Run Logs API.</p>}
  </section>;
}

function QuoteDialog({ quote, onClose }: { quote: Quote | null; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (quote && !dialog.current?.open) dialog.current?.showModal();
  }, [quote]);
  return <dialog ref={dialog} onClose={onClose} aria-labelledby="quote-dialog-title">
    {quote && <><div className="card-heading"><h2 id="quote-dialog-title">Quote {quote.id}</h2><button className="secondary" onClick={() => dialog.current?.close()}>Close</button></div>
      <blockquote>{quote.stored ? quote.text : `“${quote.text}”`}</blockquote>
      <dl><dt>Article</dt><dd>{quote.article}</dd><dt>Source</dt><dd>{quote.stored ? quote.source : `${quote.source} demo fixture`}</dd><dt>Publication date</dt><dd>{quote.date}</dd><dt>Category</dt><dd>{quote.category}</dd><dt>Status</dt><dd>{quote.status}</dd></dl>
      {quote.stored && <VerificationHistory key={quote.id} quoteId={quote.id} />}
    </>}
  </dialog>;
}

function VerificationHistory({ quoteId }: { quoteId: number }) {
  const [history, setHistory] = useState<LoadState<QuoteHistory[]>>({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    readApi<{ items: QuoteHistory[] }>(`quotes/${quoteId}/history`, controller.signal)
      .then(({ items }) => { if (!controller.signal.aborted) setHistory({ status: 'ready', data: items }); })
      .catch(() => { if (!controller.signal.aborted) setHistory({ status: 'error' }); });
    return () => controller.abort();
  }, [quoteId]);
  return <section className="quote-history">
    <h3>Verification history</h3>
    {history.status === 'ready' ? <ol>{history.data.map((check, index) => <li key={index}>
      <strong>Run {check.run_id} · {check.run_status}</strong>
      <span>{new Date(check.checked_at).toISOString()} · paragraph {check.paragraph_index + 1}, offsets {check.start_offset}–{check.end_offset}</span>
    </li>)}</ol> : history.status === 'loading' ? <p role="status">Loading verification history…</p> : <p role="alert">Couldn’t load verification history.</p>}
  </section>;
}
function App() {
  const [active, setActive] = useState<Tab>('Overview');
  const [selected, setSelected] = useState<Quote | null>(null);
  return <div className="app">
    <a className="skip-link" href="#main">Skip to content</a>
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark" aria-hidden="true">“</span><span>Media Quotes<small>Intelligence</small></span></div>
      <nav aria-label="Dashboard">{tabs.map((tab, index) => <button type="button" key={tab} aria-current={active === tab ? 'page' : undefined} onClick={() => setActive(tab)}>
        <span className={`nav-icon icon-${index}`} aria-hidden="true" />{tab}
      </button>)}</nav>
      <div className="sidebar-note"><span className="mode-dot" /> Offline demo</div>
    </aside>
    <main id="main">
      <div className="workspace-signals" aria-hidden="true">
        <div className="workspace-rail"><span /><span /><span /></div>
        <div className="workspace-rail"><span /><span /><span /></div>
      </div>
      <header className="topbar"><span>{active}</span>{active === 'Overview' && <span className="top-date">Demo report dated 30 November 2026</span>}</header>
      <div className="content" key={active}>
        {active === 'Overview' ? <>
          <section className="hero">
            <div className="hero-signal" aria-hidden="true">
              <span className="signal-glow" />
              <span className="signal-sweep" />
              <span className="signal-point" />
              <span className="signal-point" />
              <span className="signal-point" />
              <span className="signal-point" />
            </div>
            <div><p className="hero-kicker">Ukraine war monitoring</p><h1>Media brief</h1><p className="hero-period">{reportDates} <span>·</span> Synthetic demo</p></div>
            <button className="primary" onClick={() => setActive('Reports')}>Read latest report</button>
          </section>
          <section className="metrics" aria-label="Report totals">
            <div className="metric"><span>Verified quotes</span><strong>{verified.length}</strong><small>Eligible for the report</small></div>
            <div className="metric"><span>Publishers</span><strong>{new Set(quotes.map((quote) => quote.source)).size}</strong><small>BBC and Reuters</small></div>
            <div className="metric"><span>Report sections</span><strong>{categories.length}</strong><small>Across the reporting period</small></div>
            <div className="metric"><span>Superseded</span><strong>{quotes.length - verified.length}</strong><small>Retained in the quote database</small></div>
          </section>
          <div className="overview-grid"><Activity /><SourcePanel /></div>
          <QuoteTable onSelect={setSelected} full={false} />
        </> : <>
          <div className="page-heading"><h1>{active}</h1><p>{active === 'Reports' ? 'Markdown files generated by the local pipeline' : 'Records from PostgreSQL'}</p></div>
          {active === 'Quote database' ? <StoredQuotes onSelect={setSelected} /> : active === 'Reports' ? <Reports /> : <RunLogs />}
        </>}
      </div>
    </main>
    <QuoteDialog quote={selected} onClose={() => setSelected(null)} />
  </div>;
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
