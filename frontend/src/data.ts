export type Source = 'BBC' | 'Reuters';

export interface Quote {
  id: number;
  text: string;
  source: Source;
  date: string;
  category: string;
  article: string;
  status: 'Verified' | 'Superseded';
}

export const quotes: Quote[] = [
  { id: 12, text: 'The next round of talks will focus on security guarantees.', source: 'Reuters', date: '2026-11-29', category: 'Peace Initiatives', article: 'Fictional diplomatic briefing', status: 'Verified' },
  { id: 11, text: 'We expect the next support package to arrive before winter peaks.', source: 'BBC', date: '2026-11-28', category: 'International Support', article: 'Fictional winter support briefing', status: 'Verified' },
  { id: 10, text: 'The new measures will tighten restrictions on financing.', source: 'Reuters', date: '2026-11-28', category: 'Sanctions', article: 'Fictional sanctions announcement', status: 'Verified' },
  { id: 9, text: 'Repair teams restored service to three additional districts.', source: 'BBC', date: '2026-11-27', category: 'Resources and Capabilities', article: 'Fictional infrastructure update', status: 'Verified' },
  { id: 8, text: 'The delegations agreed to meet again this week.', source: 'Reuters', date: '2026-11-26', category: 'Peace Initiatives', article: 'Fictional talks update', status: 'Verified' },
  { id: 7, text: 'The rate of strikes increased during the past week.', source: 'BBC', date: '2026-11-26', category: 'War Intensity', article: 'Fictional weekly security briefing', status: 'Verified' },
  { id: 6, text: 'The aid commitments agreed this month will continue.', source: 'BBC', date: '2026-11-25', category: 'International Support', article: 'Fictional aid briefing', status: 'Verified' },
  { id: 5, text: 'The new shipping rules will take effect next month.', source: 'Reuters', date: '2026-11-24', category: 'Sanctions', article: 'Fictional trade update', status: 'Verified' },
  { id: 4, text: 'The talks are scheduled to begin on Monday.', source: 'Reuters', date: '2026-11-22', category: 'Peace Initiatives', article: 'Fictional schedule announcement', status: 'Superseded' },
  { id: 3, text: 'Priority repairs will focus on the local power network.', source: 'BBC', date: '2026-11-21', category: 'Resources and Capabilities', article: 'Fictional recovery briefing', status: 'Verified' },
  { id: 2, text: 'Deliveries are expected to continue through December.', source: 'Reuters', date: '2026-11-19', category: 'International Support', article: 'Fictional delivery update', status: 'Verified' },
  { id: 1, text: 'The daily count of strikes was lower earlier this week.', source: 'BBC', date: '2026-11-17', category: 'War Intensity', article: 'Fictional field update', status: 'Verified' },
];

export const runs = [
  { id: 'RUN-008', date: '30 Nov 2026, 08:00 UTC', source: 'BBC', stage: 'Fixture quote verification', count: 6, status: 'Succeeded' },
  { id: 'RUN-007', date: '30 Nov 2026, 08:00 UTC', source: 'Reuters', stage: 'Fixture quote verification', count: 6, status: 'Succeeded' },
  { id: 'RUN-006', date: '29 Nov 2026, 08:15 UTC', source: 'BBC', stage: 'Missing publication metadata', count: 0, status: 'Failed' },
];

export const reportDates = '16–29 November 2026';

export function formatDate(date: string) {
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric', month: 'short', timeZone: 'UTC',
  }).format(new Date(date));
}
