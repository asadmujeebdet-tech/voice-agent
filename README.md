# Voice Agent

A multilingual, voice-first marketing analytics assistant for **Google Ads, AdMob and Google Analytics 4 (GA4)**. It helps users ask questions about reporting data in English, Urdu and Punjabi, then retrieves figures through deterministic, read-only Google API integrations.

The LLM is used to interpret language and propose a constrained report plan. It does **not** receive Google credentials, execute SQL/GAQL, construct API URLs, or directly call Google APIs. Python validates every proposed plan and the registered reporting readers retrieve the data.

## Current architecture

- **LLM:** Hugging Face Inference Providers (hosted inference; no local Qwen/Ollama model download).
- **Speech recognition:** faster-whisper running locally.
- **Voice activity detection:** local Silero VAD when its optional model is installed; otherwise the built-in detector.
- **Text-to-speech:** Piper running locally with voice files downloaded on demand.
- **Backend:** Python 3.12, FastAPI and Uvicorn.
- **Frontend:** Vite application in `frontend/`.
- **Google access:** OAuth-based read-only reporting access. Credentials remain on the backend/local machine.

> **Important deployment distinction:** Hugging Face hosts the LLM inference. The current Voice Agent application is still a Windows, single-user desktop/loopback application (it uses a local server, Windows DPAPI credential storage and a loopback origin). It is not yet a public multi-user cloud deployment. Moving the whole application to a cloud host requires a separate deployment/security migration for OAuth storage, host/origin settings, session security, microphone access and persistent storage. Do not expose the current local server directly to the internet.

## Requirements

- Windows 10/11, 64-bit.
- CPython **3.12 x64**.
- Node.js and npm (used to build the frontend).
- Internet connection.
- A Hugging Face account and an Inference Providers token for LLM requests.
- Google Cloud OAuth Desktop application credentials for connecting Google reporting accounts.

The application can open without a Hugging Face token, but AI interpretation and free-form assistant conversation will not work. Deterministic report controls and supported fast parsing may still be available.

## Quick start (Windows)

1. Download or clone this repository.
2. Install CPython 3.12 x64 and Node.js.
3. Open the project folder.
4. Run `Setup.cmd` and wait for dependency installation, frontend build and automated tests.
5. Configure the Hugging Face token as described below.
6. Run `Start.cmd`.

The first setup creates the local configuration file at:

```text
%LOCALAPPDATA%\VoiceAgent\config.json
```

The project template is `config.example.json`. Existing local settings are not overwritten by setup.

### Speech models

The LLM no longer needs Ollama or a multi-gigabyte Qwen download. Speech models are separate:

- Run `Models.cmd` to download the configured faster-whisper model.
- The setup command may offer optional Piper voices. Review each voice's license before downloading it.
- If you do not install a matching Piper voice, the assistant can still display the answer as text; voice playback may be unavailable.

The speech models are stored outside the repository under `%LOCALAPPDATA%\VoiceAgent\models` and `%LOCALAPPDATA%\VoiceAgent\voices`.

## Hugging Face credentials

### 1. Create an access token

1. Sign in at [Hugging Face](https://huggingface.co/).
2. Open [Access Tokens](https://huggingface.co/settings/tokens).
3. Create a **fine-grained** token.
4. Grant the token the permission **Make calls to Inference Providers**.
5. Copy the token. Treat it like a password.

Do not paste the token into `config.json`, Python source code, frontend files, GitHub issues, or this repository. The backend reads it from the `HF_TOKEN` environment variable.

### 2. Set the token on Windows

Open PowerShell. For the current PowerShell window only:

```powershell
$env:HF_TOKEN = "hf_your_token_here"
.\Start.cmd
```

To save it for future terminals:

```powershell
setx HF_TOKEN "hf_your_token_here"
```

After using `setx`, close PowerShell/Command Prompt and open a **new** terminal before running `Start.cmd`.

To check that the variable exists without printing the secret:

```powershell
if ($env:HF_TOKEN) { "HF_TOKEN is set" } else { "HF_TOKEN is missing" }
```

If you previously exposed a token in a screenshot, chat, source file or public repository, revoke it in Hugging Face settings and create a new one.

### 3. Cloud-host environment variables

When the complete application is migrated to a cloud host, add `HF_TOKEN` as a **server-side secret/environment variable** in that hosting provider's dashboard. Never use a frontend variable such as `VITE_HF_TOKEN` and never send the token to the browser.

The current repository is not yet ready to deploy as a public cloud web service; see [Current architecture](#current-architecture).

## Select or change the Hugging Face model

The model is selected in the local configuration file:

```text
%LOCALAPPDATA%\VoiceAgent\config.json
```

Example:

```json
{
  "model": "deepseek-ai/DeepSeek-V4.1-Flash:cheapest",
  "threads": 4,
  "whisper": "small",
  "ads_version": "v26",
  "voices": {},
  "publishers": [],
  "prefetch_interval_minutes": 0,
  "prefetch_ttl_seconds": 1800
}
```

To change the model:

1. Open the [Hugging Face Inference Models catalogue](https://huggingface.co/inference/models).
2. Search for a conversational/chat-completion model.
3. Open its model page and confirm that at least one Inference Provider currently serves it.
4. Review the provider price, context length, supported features and model terms.
5. Copy the exact model ID shown by Hugging Face.
6. Replace the value of `model` in `config.json`.
7. Save the file and restart Voice Agent.

Examples of model ID formats:

```text
deepseek-ai/DeepSeek-V4.1-Flash:cheapest
owner/model-name
owner/model-name:provider-name
```

The `:cheapest` suffix asks Hugging Face routing to select the lowest-price provider available for that model. It does **not** mean the request is free. You can also pin a provider by using its provider suffix if that provider is listed on the model page.

The default model in `config.example.json` is an example starting point, not a guarantee of availability, a free tier, or a fixed price. Provider availability and pricing can change. If a model returns an unavailable-model or provider error, choose another model that is currently listed with an active provider.

### Is Hugging Face inference free?

**Do not assume hosted inference is free.** Hugging Face's current pricing documentation says Free accounts have no included monthly Inference Providers credits. Free users must purchase credits or upgrade; PRO, Team and Enterprise accounts currently receive monthly compute credits subject to their plan terms. Requests are billed according to the selected provider/model. Check the live [pricing documentation](https://huggingface.co/docs/inference-providers/pricing) before using the application.

A free-to-download model is not the same as free cloud hosting. The model weights may be open, but someone still pays for the compute used to generate responses.

## Google API credentials

Voice Agent uses Google OAuth to read reporting data from accounts the signed-in Google user is allowed to access.

1. In Google Cloud Console, select or create the project for the application.
2. Enable the Google APIs required by the reporting sources you intend to use (Google Analytics Data API, Google Ads API and AdMob API as applicable).
3. Configure the OAuth consent screen and add the appropriate test users if the app remains in testing.
4. Create an OAuth client with application type **Desktop app**.
5. Download the OAuth client JSON.
6. Run `Credentials.cmd` and select/provide the downloaded Desktop OAuth JSON.
7. Follow the app's Google sign-in flow and grant the requested read-only reporting permissions.

Keep the original OAuth JSON private. Voice Agent stores the imported client and account tokens locally; do not commit them.

Google Ads access may additionally require an approved Google Ads developer token and appropriate account access. API access is determined by Google permissions; this application cannot grant itself access to accounts.

## Run and test

| Command | Purpose |
|---|---|
| `Setup.cmd` | Create the Python environment, install dependencies, build the frontend and run tests |
| `Start.cmd` | Start Voice Agent |
| `Build.cmd` | Build the frontend |
| `Credentials.cmd` | Import Google Desktop OAuth credentials |
| `Models.cmd` | Download local speech assets (Whisper/VAD and optional Piper voices) |
| `Health.cmd` | Run local health checks |
| `Test.cmd` | Run automated tests |

Manual test command after setup:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -b -s tests -t .
```

## Troubleshooting

### Hugging Face token missing

- Check that `HF_TOKEN` is set in the terminal that launches Voice Agent.
- If you used `setx`, open a new terminal.
- Confirm the token has **Make calls to Inference Providers** permission.
- Do not add the token to the JSON config or frontend.

### Unauthorized / forbidden response

Create a new fine-grained token with Inference Providers permission. Revoke any token that may have been exposed.

### Insufficient credits / rate limit

Check Hugging Face billing, usage, provider limits and the selected model's current price. The application does not bypass provider quotas.

### Model unavailable

Check the model page and the [Inference Models catalogue](https://huggingface.co/inference/models). Select a chat model with a currently active provider. A model being present on the Hub does not guarantee that a hosted provider serves it.

### Speech recognition or playback unavailable

The LLM and speech models are separate. Run `Models.cmd` to install the configured local Whisper model. Install a compatible Piper voice for the language you want to hear. The HF token does not automatically install these local speech assets.

### Google account or report unavailable

Confirm that the signed-in Google account has access to the relevant GA4 property, Google Ads account or AdMob publisher. Check the enabled APIs, OAuth consent configuration and any required Google Ads developer token.

## Security model

- Google API integrations are intended for read-only reporting.
- The LLM proposes a constrained plan; Pydantic validation and deterministic Python code decide which registered reporting reader can run.
- The LLM cannot directly execute Google API requests, SQL or GAQL.
- Hugging Face tokens and Google OAuth credentials belong on the backend/local machine only.
- Do not log, commit or expose secrets.
- Do not expose the current loopback server to the public internet. A cloud deployment requires proper authentication, HTTPS, secure token storage, per-user isolation, rate limiting, CORS/CSRF protections and a production host configuration.

## Useful links

- [Hugging Face Inference Providers](https://huggingface.co/docs/inference-providers)
- [Chat Completion API](https://huggingface.co/docs/inference-providers/en/tasks/chat-completion)
- [Inference Providers pricing](https://huggingface.co/docs/inference-providers/pricing)
- [Inference Models catalogue](https://huggingface.co/inference/models)
- [Hugging Face access tokens](https://huggingface.co/settings/tokens)
- [Google Cloud Console](https://console.cloud.google.com/)
