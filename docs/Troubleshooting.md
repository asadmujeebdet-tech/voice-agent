# Troubleshooting

Start with Health.cmd. A CHECK line identifies a missing prerequisite. Optional voice, OAuth or Ads settings may be absent during initial setup. The health check uses local file and service status, without fetching analytics.

| Symptom | What to do |
| --- | --- |
| Setup fails or no compatible wheel | Confirm 64-bit CPython 3.12 with py -3.12 --version. Extract to a short writable path. Check internet, available storage and the x64 Visual C++ runtime. If setup reports Permission denied for `.venv\Scripts\python.exe`, close any running Voice Agent processes and run Setup.cmd again; an existing Python environment is reused. |
| Session closed or blank browser | Run Start.cmd. Use Enter in the running console for a fresh launch link, allow first-party cookies, and keep the exact 127.0.0.1 address. Use only one server. If the distribution is damaged, restore the ZIP or run Build.cmd. |
| Port in use | Stop the previous instance before relaunch. Do not change just the callback or just the backend port. The same origin is used by the browser, OAuth and tests. |
| Ollama offline or model missing | Start Ollama and check ollama list. Match the installed tag in config.json. Use a recent Ollama build with JSON schema support and local Qwen3. A first model load can be slow. Close memory-heavy apps. |
| Invalid plan or unclear result | Name one source, entity and period. For ambiguous app names choose an ID. Select the source manually. Use Analytics Overview, Apps or Campaigns to bypass the planner. A follow-up refers to the last successful assistant plan in the current chat. Reopening a history item starts a new context. |
| Sign-in denied or redirect mismatch | Use a Desktop credential in the same Cloud project. Add the identity as a test user if appropriate. Start one new sign-in, allow the requested consent and finish within ten minutes. Check organization restrictions and the loopback redirect documented in Google.md. |
| Reconnect required | A grant can expire, be revoked or lose scopes. Reconnect the affected identity. For an external Testing project expect periodic reauthorization. |
| Permission or API errors | Check enabled APIs, OAuth grants, Analytics property restrictions, publisher roles, Google Ads API project access level and manager links. A grant does not automatically confer Google product permissions. Refresh discovery after access changes. |
| AdMob publisher absent | Check the active AdMob web account, sign in with the right user and add actual publisher IDs to config.json if necessary. Restart and refresh. |
| Empty, truncated or unexpectedly different metrics | Check the resource ID, time zone, account currency, filters and matching report definition. Network revenue differs from mediation. GA4 total revenue can include other revenue streams. Test completed days and narrow the range. No row does not necessarily mean zero. |
| Slow discovery or quota error | Refresh requests property metadata for each accessible property and customer. Allow discovery to finish before sending another request. Wait for quotas to reset. HTTP 429 and selected service failures have bounded retries. |
| Microphone unavailable | Use current Chrome or Edge. Allow microphone access in Windows and the browser. Use Settings → Find microphones, select the connected input and check the meter. Use Dictation to stop and review text. In Hands-free, pause to send and choose End mic when done. Keep clips between 0.2 and 60 seconds. |
| Transcript inaccurate | Use a language hint, a quiet environment and a longer phrase. Review and correct text before sending. The multilingual small model is a speed and accuracy compromise. |
| Text only or silent voice | Inspect Settings for detected languages. Copy both voice files, check metadata and restart. Test playback manually if autoplay is blocked. A compatible local voice for the exact language is required. |
| DPAPI cannot unlock | Use the original Windows profile and machine. Do not copy vault files to another PC. Revoke old grants through Google before setting up a fresh installation. |
| Invalid configuration | Compare your JSON with config.example.json. Use forward slashes for custom file paths. Use no comments, trailing commas, secrets or additional keys. |
