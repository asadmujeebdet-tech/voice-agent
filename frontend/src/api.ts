export type Resource = {
  owner: string;
  name: string;
  id: string;
  zone: string;
  currency: string;
  key: string;
  source: string;
};
export type Accounts = {
  identities: { owner: string; name: string; issues: string[] }[];
  resources: Resource[];
  notice: string;
  refreshing?: boolean;
  oauth?: boolean;
  catalog?: {
    aliases: Record<string, Record<string, string>>;
    groups: Record<string, string[]>;
  };
};
export type Status = {
  model: string;
  ollama: string;
  whisper: string;
  stt: boolean;
  silero_vad?: boolean;
  voices: string[];
  languages: string[];
  oauth: boolean;
  version: string;
  prefetch_enabled?: boolean;
  prefetch_interval_minutes?: number;
  prefetch_budget_daily?: number;
  background_account_refresh_hours?: number;
  timings?: Record<
    string,
    { last_ms: number; average_ms: number; samples: number }
  >;
  cache?: {
    entries: number;
    payload_bytes: number;
    oldest: string | null;
    newest: string | null;
  };
  google_usage?: {
    requests: number;
    retries: number;
    errors: number;
    by_source: Record<string, number>;
  };
};
type Cell = {
  key: string;
  value: string;
  prior: string;
  delta: string;
  change: string;
};
type Point = {
  date: string;
  value: string;
  y: number | null;
  delta: string;
  change: string;
  flag: boolean | null;
};
export type Report = {
  type?: string;
  identity: string;
  answer: string;
  spokenLanguage: string;
  source: string;
  resource: string;
  id: string;
  zone: string;
  currency: string;
  range: string;
  comparison: string;
  fetched: string;
  plan: Record<string, string>;
  cards: Cell[];
  ranking: (Cell & { name: string; id: string })[];
  series: Point[];
  warnings: string[];
  followups?: string[];
  multi_tasks?: {
    source: string;
    metric: string;
    value: string;
    prior_value: string;
    currency: string;
    date_range: string;
    comparison_range: string;
    status: string;
  }[];
  calculations?: {
    source: string;
    metric: string;
    currency: string;
    delta: string;
    percent_change: string;
  }[];
  portfolio?: {
    source?: string;
    currency: string;
    accounts: {
      name: string;
      id: string;
      zone: string;
      cards: Cell[];
      range: string;
      answer: string;
      comparison?: string;
      fetched: string;
      ranking?: { name: string; value: string; id: string }[];
    }[];
    cards: Cell[];
    top_account?: { name: string; value: string; metric: string };
  }[];
};
export const source: Record<string, string> = {
  ga4: "GA4",
  realtime: "GA4 Realtime",
  admob: "AdMob",
  ads: "Google Ads",
};
export const metrics: Record<string, string[]> = {
  ga4: ["users", "new_users", "total_users", "sessions", "engaged_sessions", "engagement_rate", "events", "key_events", "revenue"],
  realtime: ["users", "events"],
  admob: ["revenue", "clicks", "impressions", "ctr", "ecpm"],
  ads: [
    "spend",
    "campaigns",
    "clicks",
    "impressions",
    "ctr",
    "cpc",
    "conversions",
    "conversion_rate",
    "interactions",
  ],
};
export const mediationMetrics = [
  "revenue",
  "ad_requests",
  "matched_requests",
  "match_rate",
  "clicks",
  "impressions",
  "impression_ctr",
  "ecpm",
  "ad_load_latency",
];
export const label = (s: string) =>
  (
    ({
      users: "Active users",
      new_users: "New users",
      total_users: "Total users",
      engaged_sessions: "Engaged sessions",
      engagement_rate: "Engagement rate",
      campaigns: "Campaigns",
      ctr: "CTR",
      cpc: "CPC",
      conversion_rate: "Conversion rate",
      key_events: "Key events",
      ad_requests: "Ad requests",
      matched_requests: "Matched requests",
      match_rate: "Match rate",
      impression_ctr: "Impression CTR",
      ecpm: "eCPM",
      ad_load_latency: "Ad load latency (s)",
    }) as Record<string, string>
  )[s] || s[0].toUpperCase() + s.slice(1);
const launch = location.hash.slice(1);
history.replaceState(null, "", "/");
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch("/api/" + path, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      "X-Voice": "1",
      "Content-Type": body instanceof Blob ? "audio/wav" : "application/json",
      ...(path === "unlock" ? { "X-Launch": launch } : {}),
    },
    body: body instanceof Blob ? body : JSON.stringify(body),
  });
  if (!res.ok) throw Error((await res.json()).error || "Local request failed.");
  return path === "speak" ? ((await res.blob()) as T) : await res.json();
}
export async function init() {
  if (launch) await api("unlock", {});
}
