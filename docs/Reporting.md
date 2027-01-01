# Reporting semantics

## Boundaries

The browser submits a question or an explicit control selection. The local planner sends text and the previous validated plan to the fixed Ollama endpoint. Qwen3 uses non-streamed constrained JSON with thinking off, temperature zero and a 4096-token context. Python validates tool, metric, dates, group, account scope, limits and literal filters. The registry dispatches to a fixed reader. The model receives no tokens, raw analytics or arbitrary HTTP/GAQL capability.

A direct report uses a single authorized resource. All matching accounts and groups run individual reports and show separate currency subtotals. Shared reporting IDs count once across identities. Auto-selection requires a unique match. Ambiguous names require a selection. A selected resource is a hard boundary. An exact entity ID or name is preferred to a unique substring. Current-period matches use the same ID for comparisons. The application performs no currency conversion, inferred campaign mapping or forecasting. Active users may overlap and remain separate per GA4 property. A partial result identifies failed accounts.

## Data sources

| Source | Coverage and constraints |
| --- | --- |
| GA4 historical | totalRevenue in property currency, activeUsers, eventCount, sessions or keyEvents. App grouping uses streamId and platform, excluding web. Campaigns use sessionCampaignId and sessionCampaignName. They can include non-Ads campaigns. Period users and sessions are queried separately because summing daily values can double count. Multi-group distinct counts show rankings without an invented total. Restricted metrics fail closed. |
| GA4 Realtime | Active users or events for the default rolling 30 minutes, with a UTC retrieval time. No historical comparison. |
| AdMob Network | Estimated earnings, impressions and clicks, by date and optionally APP. This is the Network report. It does not represent third-party mediation earnings or finalized payouts. The account reporting zone is used without a time-zone override. |
| AdMob Mediation | Earnings, impressions, clicks, requests, matches, rates, observed eCPM and latency. Grouping includes app, country, format, platform, version, mediation group, ad source and instance. Missing fields can prevent a usable report. |
| Google Ads | Campaign-level cost, impressions, clicks, interactions and conversions segmented by day. Campaigns are keyed by ID. App grouping includes only campaign.app_campaign_setting.app_id values explicitly returned by Google. Spend in all campaigns may exceed app-attributed spend. |

The UI labels the source, identity, ID, period, time zone and retrieval time. Money includes its currency. Date ranges are inclusive in the resource's reporting time zone. Last 7, 28 or 30 days exclude today. Weeks start Monday. Previous period uses the same day count ending just before the current window. Week comparison shifts seven days. Month comparison shifts by calendar month, clamps end dates and preserves complete months. Overlaps are flagged. Custom periods allow 1–366 days from 2000 onward. Services can apply shorter limits. Google publication delays, late conversions, omitted rows and thresholding can differ from another UI. Only GA4 Realtime is a rolling live report.

## Calculations

All financial and comparison arithmetic uses Python Decimal. Chart coordinates alone use floating point. API micros are divided by 1,000,000. Cards total all included rows, including rows below the ranking limit. The selected metric is shown first. Ratios use aggregate numerators and denominators.

| Metric | Definition |
| --- | --- |
| CTR | 100 × clicks / impressions |
| CPC | total cost / clicks |
| Conversion rate | 100 × conversions / interactions. Includes fractional conversions and can exceed 100%. Google's eligible interaction definition may differ. |
| Absolute change | current minus baseline. Rate differences are percentage points. |
| Relative change | 100 × absolute change / magnitude of baseline |
| Daily change | Difference from the immediately preceding calendar day within the requested range |
| Ranking | Sort defined values high or low, with entity ID breaking ties, and undefined values last. The report controls show up to 10. Questions can request 1–100. |
| Anomaly | Compare each observation to the preceding seven consecutive observed days. Flag an absolute modified z-score above 3.5 using 0.67449 × deviation / median absolute deviation. A change from seven identical values is flagged. Other zero-dispersion or incomplete baselines are unscored. |

An em dash means unavailable, including division by zero. Missing days remain gaps. A successful API-reported zero remains zero. Empty reports, truncated streams, currency mismatches and invalid metric payloads cannot generate a substitute total. The report cap is 100,000 rows. Ads pages are collected with page tokens. Narrow dates when a cap is reached. Outliers are indicators, with no implied cause.

## Implementation map

- agent/core.py defines Pydantic contracts and date arithmetic.
- agent/planner.py handles language hints, Ollama and tool routing. Add a new reader by extending the contracts, registry, parsing, tests and UI options.
- agent/auth.py isolates DPAPI, identity grants and refresh. agent/google.py handles Google transport and discovery. agent/reports.py normalizes provider rows.
- agent/analytics.py calculates results and agent/language.py produces deterministic summaries. No model-generated figure is rendered.
- agent/speech.py defines recognition and synthesis protocols. Swap implementations in Service. One Whisper model and the most recently used Piper voice are retained. Inference for each adapter is serialized.
- agent/server.py handles loopback requests, the launch credential and conversation state. The frontend is React, TypeScript, Tailwind and Vite. SVG charts and the canvas waveform run locally.

Reference material includes the [GA4 schema](https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema), [Realtime method](https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/properties/runRealtimeReport), [AdMob Network method](https://developers.google.com/admob/api/reference/rest/v1/accounts.networkReport/generate), [Ads campaign fields](https://developers.google.com/google-ads/api/fields/v26/campaign), [Ads omitted rows](https://developers.google.com/google-ads/api/docs/reporting/zero-metrics) and [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs).

## Local report cache

The process reuses a report for up to 30 minutes, or one minute for today, this week and this month. Realtime bypasses caching. Keys include identity, source, ID, plan and resolved reporting dates. Check the original fetch time on each account. Clear report cache in Diagnostics to force a new read. New installations disable prefetch by default. Existing config files retain their schedule.
