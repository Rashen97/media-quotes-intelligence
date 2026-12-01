import { StrictMode, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { formatDate, type Quote } from './data';
import { readApi, type QuoteHistory, type StoredQuote } from './api';
import './styles.css';

const tabs = ['Overview', 'Quote database', 'Reports', 'Run logs'] as const;
type Tab = typeof tabs[number];
type OverviewData = {
  totals: { verified: number; superseded: number; categories: number };
  sources: { name: string; count: number }[];
  activity: { day: string; count: number }[];
  latest_quotes: StoredQuote[];
};

function downloadReport(name: string, markdown: string) {
  const file = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
  const href = URL.createObjectURL(file);
  const link = document.createElement('a');
  link.href = href;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(href), 1000);
}

function Activity({ days }: { days: OverviewData['activity'] }) {
  const maximum = Math.max(1, ...days.map((day) => day.count));
  const period = `${formatDate(days[0].day)} – ${formatDate(days[days.length - 1].day)}`;
  return (
    <section className="card activity" aria-labelledby="activity-title">
      <div className="card-heading">
        <div><h2 id="activity-title">Quote activity</h2><p>Newly stored quotes by extraction date (UTC)</p></div>
        <span className="date-badge">14 days</span>
      </div>
      <div className="plot" role="list" aria-label={`Daily quote totals, ${period}`}>
        {days.map(({ day, count }, index) => (
            <div className="plot-day" role="listitem" key={day} title={`${formatDate(day)}: ${count} quotes`}>
              <span className="sr-only">{formatDate(day)}: {count} quotes</span>
              <div className="bar-stack" aria-hidden="true" style={{ animationDelay: `${index * 25}ms` }}>
                {count ? <span className="bar bbc" style={{ height: `${Math.max(3, count / maximum * 96)}px` }} /> : <span className="bar zero" />}
              </div>
              <span className="plot-date" aria-hidden="true">{index % 2 === 0 || index === days.length - 1 ? Number(day.slice(-2)) : ''}</span>
            </div>
        ))}
      </div>
      <div className="legend"><span><i className="swatch bbc" /> Stored quotes</span><span className="legend-month">{period}</span></div>
    </section>
  );
}

function SourcePanel({ sources }: { sources: OverviewData['sources'] }) {
  return <section className="card sources">
    <h2>Source coverage</h2><p>Stored quote totals by source</p>
    {sources.length === 0 && <p>No sources have stored quotes yet.</p>}
    {sources.map(({ name, count }) => <div className="source-row" key={name}>
      <div className="source-mark bbc" aria-hidden="true">{name.charAt(0)}</div>
      <div><strong>{name}</strong></div>
      <span className="source-count">{count}</span>
    </div>)}
    <div className="source-note"><strong>Live access pending</strong><span>Fixture records are labelled by source.</span></div>
  </section>;
}

function QuoteTable({ onSelect, full, items }: {
  onSelect: (quote: Quote) => void;
  full: boolean;
  items: Quote[];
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
      <div><h2 id="quote-title">{full ? 'Quote database' : 'Latest quotes'}</h2><p>{full ? 'Filters apply to the current page of stored quotes.' : 'Most recently published stored quotes.'}</p></div>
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
          <td><button className="quote-link" onClick={() => onSelect(quote)}>{quote.text}</button><small>{quote.category}</small></td>
          <td>{quote.source}</td><td>{formatDate(quote.date)}</td><td><Status value={quote.status} /></td>
        </tr>)}</tbody>
      </table>
    </div> : <p className="empty">{items.length ? 'No quotes match these filters.' : 'No verified quotes are stored yet.'}</p>}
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
  return <>
    <QuoteTable items={items.map(toQuote)} onSelect={onSelect} full />
    <div className="pagination">
      {offset > 0 && <button className="secondary" onClick={() => load(Math.max(0, offset - quotePageSize))}>Previous page</button>}
      {next !== null && <button className="secondary" onClick={() => load(next)}>Next page</button>}
    </div>
  </>;
}

function toQuote(item: StoredQuote): Quote {
  return {
    id: item.quote_id,
    text: item.text,
    source: item.source_name,
    date: new Date(item.published_at).toISOString().slice(0, 10),
    category: item.category ?? 'Uncategorised',
    article: item.headline,
    status: item.superseded ? 'Superseded' : 'Verified',
  };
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
      <blockquote>{quote.text}</blockquote>
      <dl><dt>Article</dt><dd>{quote.article}</dd><dt>Source</dt><dd>{quote.source}</dd><dt>Publication date</dt><dd>{quote.date}</dd><dt>Category</dt><dd>{quote.category}</dd><dt>Status</dt><dd>{quote.status}</dd></dl>
      <VerificationHistory key={quote.id} quoteId={quote.id} />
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
function Overview({ onSelect, onReports }: {
  onSelect: (quote: Quote) => void;
  onReports: () => void;
}) {
  const overview = useDashboardData<OverviewData>('overview');
  return <>
    <section className="hero">
      <div className="hero-signal" aria-hidden="true">
        <span className="signal-glow" />
        <span className="signal-sweep" />
        <span className="signal-point" />
        <span className="signal-point" />
        <span className="signal-point" />
        <span className="signal-point" />
      </div>
      <div><p className="hero-kicker">Ukraine war monitoring</p><h1>Media brief</h1><p className="hero-period">Stored quotes and verification activity</p></div>
      <button className="primary" onClick={onReports}>Read latest report</button>
    </section>
    {overview.status === 'ready' ? <>
      <section className="metrics" aria-label="Database totals">
        <div className="metric"><span>Verified quotes</span><strong>{overview.data.totals.verified}</strong><small>All stored quotes</small></div>
        <div className="metric"><span>Recorded sources</span><strong>{overview.data.sources.length}</strong><small>Sources with stored quotes</small></div>
        <div className="metric"><span>Current categories</span><strong>{overview.data.totals.categories}</strong><small>Assigned to non-superseded quotes</small></div>
        <div className="metric"><span>Superseded</span><strong>{overview.data.totals.superseded}</strong><small>Retained in the quote database</small></div>
      </section>
      <div className="overview-grid"><Activity days={overview.data.activity} /><SourcePanel sources={overview.data.sources} /></div>
      <QuoteTable onSelect={onSelect} full={false} items={overview.data.latest_quotes.map(toQuote)} />
    </> : <section className="card overview-message">
      {overview.status === 'loading' ? <p role="status">Loading overview…</p> : <p role="alert">Couldn’t reach the Overview API. Start the local API and refresh.</p>}
    </section>}
  </>;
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
      <header className="topbar"><span>{active}</span></header>
      <div className="content" key={active}>
        {active === 'Overview' ? <Overview onSelect={setSelected} onReports={() => setActive('Reports')} /> : <>
          <div className="page-heading"><h1>{active}</h1><p>{active === 'Reports' ? 'Markdown files generated by the local pipeline' : 'Records from PostgreSQL'}</p></div>
          {active === 'Quote database' ? <StoredQuotes onSelect={setSelected} /> : active === 'Reports' ? <Reports /> : <RunLogs />}
        </>}
      </div>
    </main>
    <QuoteDialog quote={selected} onClose={() => setSelected(null)} />
  </div>;
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
