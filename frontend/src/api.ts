export interface StoredQuote {
  quote_id: number;
  text: string;
  source_name: string;
  published_at: string;
  category: string | null;
  headline: string;
  superseded: boolean | null;
}

export interface QuoteHistory {
  run_id: number;
  run_status: string;
  checked_at: string;
  paragraph_index: number;
  start_offset: number;
  end_offset: number;
}

export async function readApi<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(`/api/${path}`, { signal });
  if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('Dashboard API unavailable');
  }
  return response.json() as Promise<T>;
}
