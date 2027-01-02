# Voice Agent

A multilingual, voice-first marketing analytics assistant for **Google Ads, AdMob and Google Analytics 4 (GA4)**. Ask questions in English, Urdu, Roman Urdu and Punjabi, then retrieve reporting data through deterministic, read-only Google API integrations.

## Architecture

- **LLM:** Ollama running locally on your Windows PC. The default model is `qwen3:4b`.
- **Agent orchestration:** LangGraph validates and executes bounded multi-task analytics requests across registered, read-only Python reporting tools. A deterministic semantic registry grounds business terminology before execution.
- **Speech recognition:** faster-whisper running locally.
- **Voice activity detection:** local Silero VAD when its optional model is installed; otherwise the built-in detector.
- **Text-to-speech:** Piper running locally with downloaded voice files.
- **Backend:** Python 3.12, FastAPI and Uvicorn.
- **Frontend:** Vite application in `frontend/`.
- **Google access:** OAuth-based read-only reporting access. Credentials remain on your Windows machine.

**No Hugging Face token or hosted LLM account is required.** Ollama downloads and runs the LLM model on your computer. The model is not sent to a hosted inference provider by this application. Your computer needs enough RAM and disk space for the selected model.

The LLM only interprets language and proposes a constrained report plan. LangGraph routes the validated plan to registered GA4, Google Ads or AdMob reporting tools. The graph does not expose credentials to the model, and the tools reuse the existing deterministic Python readers. The LLM cannot execute SQL/GAQL, construct API URLs, or directly call Google APIs.

## Requirements

- Windows 10/11, 64-bit.
- CPython **3.12 x64**.
- Node.js and npm (used to build the frontend).
- Internet connection for setup, model downloads and Google API access.
- Ollama for Windows.
- Google Cloud OAuth Desktop application credentials for connecting Google reporting accounts.

## Quick start

1. Clone or download this repository.
2. Install CPython 3.12 x64 and Node.js.
3. Run `Setup.cmd` and wait for dependency installation, frontend build and automated tests.
4. Run `Start.cmd`.
5. On first launch, the launcher checks whether Ollama is installed and running. If it is missing, it offers to open the official Ollama download page. If the configured model is missing, it offers to download it.
6. Wait for the model download to finish, then use Voice Agent.

Official Ollama download: [ollama.com/download/windows](https://ollama.com/download/windows)

The launcher uses the local Ollama endpoint at `http://127.0.0.1:11434` and sets `OLLAMA_NO_CLOUD=1` for the local Ollama process. It does not require a Hugging Face credential.

## Ollama model setup

### Default model

The default configuration is:

```json
{
  "model": "qwen3:4b",
  "threads": 4,
  "whisper": "small",
  "ads_version": "v26",
  "ads_developer_token": "",
  "voices": {},
  "publishers": [],
  "prefetch_interval_minutes": 0,
  "prefetch_ttl_seconds": 1800,
  "entity_aliases": {
    "voice changer": "voice-translator-5067c"
  }
}
```

The first launch can offer to download `qwen3:4b` (approximately 2.5 GB; actual download size can vary). Ensure you have sufficient free disk space and a stable internet connection.

You can also download it manually in PowerShell:

```powershell
ollama pull qwen3:4b
```

Check that the model is installed:

```powershell
ollama list
```

Check the local Ollama service:

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

### Change the model

1. Install the model using Ollama, for example:

```powershell
ollama pull llama3.2:3b
```

2. Open the Voice Agent configuration:

```text
%LOCALAPPDATA%\VoiceAgent\config.json
```

3. Change the `model` field to the exact installed model tag:

```json
"model": "llama3.2:3b"
```

4. Save the file and restart Voice Agent.

The configured model must exist in `ollama list`. If it is missing, the application reports **Model missing**. You can install any compatible Ollama chat model that supports the structured JSON output used by the planner. Model quality, speed and RAM requirements vary. The default Qwen model is the project's tested starting point.

Ollama model library: [ollama.com/library](https://ollama.com/library)

### Ollama commands

| Command | Purpose |
|---|---|
| `ollama serve` | Start the local Ollama service |
| `ollama list` | List installed models |
| `ollama pull qwen3:4b` | Download the default model |
| `ollama run qwen3:4b` | Test the model interactively |
| `ollama rm qwen3:4b` | Remove a model to reclaim disk space |

Do not remove the configured model while Voice Agent is using it.

## Google Ads API setup

Google Ads requires a separate API developer token in addition to Google OAuth access. A Google identity that can open Ads in a browser is not sufficient by itself.

1. In the Google Ads manager account, request or view the API developer token in **Tools & Settings → API Center**.
2. Open `%LOCALAPPDATA%\\VoiceAgent\\config.json`.
3. Add the token locally (do not commit this file or paste the token into chat):

```json
{
  "ads_developer_token": "YOUR_DEVELOPER_TOKEN"
}
```

If the file already contains other settings, add only the `ads_developer_token` property and preserve the existing JSON. Restart Voice Agent after saving. The application sends this value only as the required Google Ads API request header. It is not sent to Ollama.

A developer token may be in Test or Explorer access. Google Ads API access level and customer permissions still apply; if Google rejects the token or project, the exact API error is shown in Google Accounts / the report response. Do not share the token publicly.

## GA4 dimensions, funnels and entity aliases

GA4 plans support breakdowns by event (`group: "event"`, dimension
`eventName`), screen (`group: "screen"`, `unifiedScreenClass`) and app
version (`group: "version"`, `appVersion`), plus metrics `new_users`,
`total_users`, `engaged_sessions` and `engagement_rate`. A single
allowlisted dimension filter can be applied, for example
`dimension_filter: "appVersion=1.55"` or
`dimension_filter: "customEvent:sound_name=air_horn"` (the sound name
must be logged by the app and registered as a GA4 custom dimension).

Drop-off questions use `action: "funnel"` with ordered `steps`, e.g.
`["SplashActivity", "LanguageActivity", "MainLandingActivity"]`. This
is an aggregate funnel (unique users per step in the period), not a
sequential GA4 funnel exploration, and the answer says so.

Colloquial entity names are resolved deterministically through
`entity_aliases` in the local config (spoken name -> exact property/app
name), and the planner receives the authorized resource names so it
never has to invent an account. Plain conversation keeps bounded
in-memory session history; account figures still come only from
verified reporting readers.

## Phase 2 — Jarvis UI, counter-questions, provider switch

The assistant screen is a dark Jarvis-style HUD: a large glowing core
with rotating rings and tick marks (cyan ready, green listening, amber
thinking, violet asking), live account readouts for GA4 / AdMob /
Google Ads, suggestion chips, and follow-up chips after every answer.

Vague questions get one human-like counter-question with choices built
from your real accounts and aliases — for example "How is the app
doing?" asks which app and whether to check users or earnings, and
"revenue" without a source asks AdMob vs GA4 plus the period. The
agent never guesses an account, metric or period.

The LLM sits behind a provider contract (`agent/providers.py`). Local
Ollama is the default. After approval, a paid OpenAI-compatible API
can be enabled without code changes:

```json
"provider": "openai_compatible",
"api_base_url": "https://api.example.com/v1",
"api_model": "your-model-name"
```

Set the key only in the `VOICE_AGENT_API_KEY` environment variable —
never in config.json. Validation, routing and the deterministic
reporting readers are identical for both providers; the model still
cannot invent figures or call Google APIs.

## Phase 3 — typed tools, prompt files, evidence verification

**Typed tools** (`agent/tools.py`): one tool per source —
`ga4_report`, `ga4_funnel`, `ga4_realtime`, `admob_report`,
`ads_report`, plus `clarify` and `converse`. The model only chooses a
tool and fills slots; each call is validated against that tool's
metric/group/action allowlists before the LangGraph graph routes it
to a deterministic reader. Invalid tools, metrics or filters fail
closed with a clarification, never a guess.

**Prompt files** (`prompts/`): edit tone, examples and business
wording without touching code — `persona.md`, `planner.md`,
`converse.md`, `clarify.md`. Required `$placeholders` are checked at
load time. Safety rules are enforced in Python, so editing a prompt
cannot remove read-only access, allowlists or evidence checks.

**Evidence verification** (`agent/evidence.py`): every number in a
reporting answer must appear in the verified evidence payload
(cards, ranking, funnel, series, ranges). An answer containing an
unverified figure is replaced with a deterministic evidence summary
and a warning — hallucinated numbers never reach the user or voice.

## Phase 4 — product-ready: English + Urdu, streaming, evals, CEO demo

- **Languages:** English and Urdu only (script + Roman Urdu) across
  questions, counter-questions, answers and voice.
- **Streaming:** provider token streaming (Ollama and paid API) with
  sentence-level delivery (`POST /api/converse-stream`, SSE) so
  speech starts on the first sentence.
- **Eval gate:** `python -m evals.run_evals` scores 42 real
  English/Urdu questions deterministically; CI threshold 85%.
- **Product packaging:** `Install.cmd`, `docs/PRODUCT.md`,
  `docs/CEO_DEMO.md` (7-minute demo script) and
  `docs/presentation.html` (CEO slides, open in any browser).

## Analytics intelligence and execution

A reporting request follows a controlled, evidence-grounded workflow:

1. The existing multilingual router handles familiar single-metric questions. Clear compound questions are sent to local Qwen3 as a structured multi-task request.
2. The semantic registry maps business terms to canonical source/metric pairs for both single-task and compound questions. It supports source-aware aliases, selected-source context, multilingual terms and the connected-source inventory. A generic metric is assigned only when its source is unambiguous; otherwise the assistant asks rather than guessing.
3. Qwen3 returns a strict Pydantic `AnalyticsRequest` containing two to four validated reporting tasks. Every task uses the existing `Plan` contract. The request validator rejects duplicate tasks, unsupported source/metric pairs, inconsistent date windows and mixed realtime/historical requests.
4. The application resolves each task against the locally authorized account inventory. The model cannot choose a resource that is not in that inventory. Multiple matching accounts require an explicit account selection or the user's All accounts scope.
5. LangGraph runs a bounded workflow: authorize resources, execute registered reporting readers, build evidence from returned report cards, and compose the answer. The graph reuses the existing cache, per-source readers and portfolio aggregation logic.
6. The evidence record preserves source, metric, resource, resource ID, timezone, currency, reporting range, fetch time, value, comparison value and completeness status.
7. Python performs supported period-change calculations from exact backend values. GA4 revenue, AdMob estimated earnings and Google Ads spend are deliberately kept separate; unlike financial measures are never subtracted or added together.
8. The final multi-source answer is composed from reporting-reader output and verified evidence. Qwen3 does not invent or rewrite metric values.

Short follow-ups to a multi-task request retain its task list and update only the date or entity explicitly changed. Conversation context is bounded to the existing session TTL and is not written to disk.

### Tool and security boundaries

- The LLM receives no OAuth tokens, credential-vault handles, HTTP clients, shell access, SQL execution or GAQL execution.
- LangGraph can call only the existing registered GA4, Google Ads and AdMob reporting readers.
- The multi-task graph accepts only pre-authorized `Resource` objects supplied by the service.
- Each request is limited to four tasks; execution is sequential and bounded. Multi-account fan-out uses the existing portfolio safeguards.
- No write tools exist. Campaigns, budgets and bids cannot be changed.
- If a task lacks an authorized resource or verifiable metric evidence, the workflow fails closed rather than filling a missing value with zero.

### Evaluation

The starter semantic regression set is in `tests/fixtures/analytics_questions.json`. It covers English and Roman Urdu examples, source/metric disambiguation, single-metric requests and cross-source requests. Run the full suite with `Test.cmd` or:

```powershell
.\\.venv\\Scripts\\python.exe -m unittest discover -s tests -t . -v
```

This is a starter regression set, not a claim of 95% production accuracy. Expand it with anonymized real user questions and measure intent, source, metric, date, entity, clarification and evidence accuracy before treating the assistant as production-ready.

## Voice runtime reliability (inspired by local-livekit)

The project selectively applies useful engineering patterns from [mahimairaja/local-livekit](https://github.com/mahimairaja/local-livekit), without importing its LiveKit runtime or replacing the existing Windows application.

- **Local-only model boundary:** speech recognition, language planning and speech synthesis remain local. Google reporting requests are the only network-dependent part of an analytics question.
- **Prewarm and reuse models:** the existing Ollama planner is warmed in the background; if the local Whisper files are installed, faster-whisper is also loaded once in that background warmup. Whisper and Piper reuse their loaded instances and protect inference with locks rather than reloading assets on every turn. If Whisper assets are absent or warmup fails, the first transcription can still load the model lazily.
- **Turn handling:** the existing Silero VAD, pre-roll buffer, end-of-speech detection and sustained-speech barge-in remain the voice session's turn controller.
- **Microphone diagnostics:** the first two seconds of received PCM are checked for exact digital silence. If the input contains only zero samples, the UI displays a non-fatal warning about Windows microphone permissions, device selection and headset mute. Quiet but nonzero input does not trigger this warning.
- **Sentence-level speech output:** Piper synthesizes sentence chunks independently so the existing browser playback can stop between chunks when a user interrupts.
- **Pipeline regression tests:** mocked WebSocket tests cover speech turns, interruptions, audio framing and microphone diagnostics without requiring a real microphone or downloaded speech models.

The reference repository demonstrates a fully local LiveKit pipeline with sherpa-onnx streaming STT, Kokoro TTS, a local turn detector and RNNoise. Those components are not drop-in replacements for this app: it uses FastAPI/WebSockets, faster-whisper, Piper, Silero VAD and Ollama/Qwen3. In particular, the reference's tiny SmolLM2 setup is a pipeline demonstration, not a replacement for Qwen3's analytics reasoning. RNNoise and sherpa-onnx are therefore not added as new dependencies in this phase.

## Google API credentials

Voice Agent uses Google OAuth to read reporting data from accounts the signed-in Google user is allowed to access.

1. In Google Cloud Console, select or create the project for the application.
2. Enable the APIs required by the reporting sources you intend to use, such as Google Analytics Data API, Google Ads API and AdMob API.
3. Configure the OAuth consent screen. Add your Google account as a test user if the app remains in testing.
4. Create an OAuth client with application type **Desktop app**.
5. Download the OAuth client JSON.
6. Run `Credentials.cmd` and follow the import instructions.
7. Complete Google sign-in and grant the requested read-only reporting permissions.

Keep the original OAuth JSON private. Imported client credentials and account tokens are stored locally; do not commit them to GitHub.

Google Ads access is controlled by the Google Cloud project that owns the OAuth Desktop client. Google Ads API Explorer/production access is applied for in that project; no developer token is requested or stored.

## Speech models

The LLM, speech recognition and voice generation are separate components:

- Run `Models.cmd` to download the configured faster-whisper speech recognition model.
- Setup may offer optional Piper voices. Review each voice's license before downloading it.
- Install a compatible Piper voice for the language you want to hear.
- Silero VAD is local; if its optional model is unavailable, the app can use its built-in fallback.

Speech models and voice files are stored outside the repository under `%LOCALAPPDATA%\VoiceAgent\models` and `%LOCALAPPDATA%\VoiceAgent\voices`.

## Commands

| Command | Purpose |
|---|---|
| `Setup.cmd` | Create Python environment, install dependencies, build frontend and run tests |
| `Start.cmd` | Start Voice Agent; checks/starts local Ollama and offers model download |
| `Build.cmd` | Build the frontend |
| `Credentials.cmd` | Import Google Desktop OAuth credentials |
| `Models.cmd` | Download local speech assets |
| `Health.cmd` | Run local health checks, including Ollama status |
| `Test.cmd` | Run automated tests |

Manual test command after setup:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -b -s tests -t .
```

## Configuration

The first setup creates the local configuration file:

```text
%LOCALAPPDATA%\VoiceAgent\config.json
```

The template is `config.example.json`. Existing user settings are preserved by setup. Change the model and other supported options in this local file, then restart the app.

Do not put Google passwords, OAuth access tokens or other secrets into `config.json`.

## Troubleshooting

### Ollama is offline

1. Confirm Ollama for Windows is installed.
2. Start Ollama from the Start menu, or run `ollama serve` in a terminal.
3. Check the local endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

4. Run `Start.cmd` again.

### Model missing

Check the configured model name in `%LOCALAPPDATA%\VoiceAgent\config.json`, then install that exact tag with `ollama pull model:tag`. Confirm it appears in `ollama list`.

### Model is slow or the PC runs out of memory

Smaller models generally need less RAM but may be less capable. Close other memory-heavy applications or select a smaller compatible Ollama model. The `threads` setting controls the CPU thread count used in the request; it does not reduce the model's disk size.

### Remote models blocked

This application expects a local Ollama model. The launcher sets `OLLAMA_NO_CLOUD=1` for the Ollama process it starts and rejects models identified by Ollama as remote. Install a local model with `ollama pull`.

### Speech recognition or playback unavailable

Run `Models.cmd` to install the configured local Whisper model. Install a compatible Piper voice for the language you want to hear. These speech assets are independent of the Ollama LLM model.

### Google account or report unavailable

Confirm that the signed-in Google account has access to the relevant GA4 property, Google Ads account or AdMob publisher. Check enabled APIs, OAuth consent configuration and the Google Ads API project access level.

## Security and deployment notes

- Google API integrations are intended for read-only reporting.
- The LLM proposes a constrained plan; Pydantic validation and deterministic Python code decide which registered reporting reader can run.
- The LLM cannot directly execute Google API requests, SQL or GAQL.
- Google OAuth credentials remain on the local machine and must never be committed or exposed.
- Ollama listens on the local machine at `127.0.0.1:11434` for this app's use.
- The current application is a Windows single-user desktop/loopback application, not a public multi-user cloud service. Do not expose its local server directly to the internet. A future cloud deployment would need a separate authentication, credential-storage, session-isolation, HTTPS and production-hosting design.

## Useful links

- [Ollama for Windows](https://ollama.com/download/windows)
- [Ollama model library](https://ollama.com/library)
- [Ollama API documentation](https://github.com/ollama/ollama/blob/main/docs/api.md)
- [Google Cloud Console](https://console.cloud.google.com/)
