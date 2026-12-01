export interface Quote {
  id: number;
  text: string;
  source: string;
  date: string;
  category: string;
  article: string;
  status: 'Verified' | 'Superseded';
}

export function formatDate(date: string) {
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric', month: 'short', timeZone: 'UTC',
  }).format(new Date(date));
}
