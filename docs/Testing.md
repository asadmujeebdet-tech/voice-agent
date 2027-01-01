# Test and verification guide

## Automated offline tests

Run **Test.cmd** after setup, or use the following from the extracted folder.

```bat
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
```

The suite covers initialization, launch and session guards, OAuth state and mock refresh/revocation, multiple identities, direct and manager discovery, mocked Google response parsing, GA4 period totals and restrictions, AdMob micros and stream termination, Ads paging, dates, changes, ratios, language routing, WAV validation, local-only voice fallback, mocked structured tool calls, absent services, rejection of unknown fields, database import checks and bundled assets. Ollama first-launch tests simulate the installer, local service and model download. All report fixtures are synthetic and isolated under tests. No live credentials are needed.

To repeat the TypeScript check and production build, run **Build.cmd**, or use `npm ci` followed by `npm test` in frontend with Node 24. The lockfile includes Windows x64 native packages. The shipped production assets do not need node_modules.

The optional Chromium smoke test uses fake media, a mocked transcript, an in-memory vault and a synthetic report. Close Voice Agent first. Install Playwright only for development.

```bat
.venv\Scripts\python.exe -m pip install playwright
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m tests.browser_smoke
```

The test uses two separate identities and checks the selected account for both text and streamed audio. The test validates microphone recording through PCM decoding, a narrow viewport, loading a report, the calculated total and history navigation.

## Opt-in real checks

Run only the desired commands under the Windows account that owns the installation. Stop the UI first. No test prints secrets or analytics figures.

```bat
.venv\Scripts\python.exe -m tests.live --windows
.venv\Scripts\python.exe -m tests.live --ollama
.venv\Scripts\python.exe -m tests.live --voice
.venv\Scripts\python.exe -m tests.live --google
```

The Windows check performs an isolated DPAPI round trip. The Ollama check validates one local question. Voice checks load Whisper on silence and synthesize short phrases with detected supported voices. These do not measure pronunciation or recognition accuracy. The Google option explicitly contacts enabled services with your grants and consumes API quota. It discovers all connected resources, requests yesterday's data from each, and checks GA4 Realtime. NO ROWS means the call succeeded without usable data. Missing products or inaccessible resources require review in Google Accounts.

For acceptance, compare one completed day per source against its own console using identical time zone, currency, date and filters. Try an ambiguous name, an unauthorized property, a period with no rows and a multi-day comparison. Check two identities with the same property. Test consent and revocation with a dedicated, disposable grant. Try the microphone in your preferred languages, confirm the transcript, check the spoken answer and verify text fallback when the appropriate voice is missing.

## Release checks

Python 3.12, Linux x64 and Node 24 were used for the release checks. The automatic suite uses synthetic Google responses. Separate CPU checks ran the local Qwen3 4B model, Whisper Tiny and English Piper. The voice test used synthesized English input with a simulated Ads report. It did not use physical audio equipment. Windows wheel availability was checked separately. Windows execution, the native credential picker, DPAPI, live Google consent and Google report access still require a Windows profile and the user's grants. Model and accent quality will vary. The default Whisper small and additional voice languages were not exercised in these checks.
