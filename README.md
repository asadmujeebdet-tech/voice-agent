# Voice Agent

A multilingual, voice-first marketing analytics assistant for **Google Ads, AdMob and Google Analytics 4 (GA4)**. Ask questions in English, Urdu, Roman Urdu and Punjabi, then retrieve reporting data through deterministic, read-only Google API integrations.

## AI models

The hosted AI pipeline uses Hugging Face Inference Providers:

| Role | Model | What it does |
|---|---|---|
| Chat and report planning | `Qwen/Qwen4-35B-A3B` | Understands typed or transcribed questions and proposes a constrained report plan |
| Speech recognition (STT) | `openai/whisper-large-v3-turbo` | Converts microphone audio to text |
| Speech generation (TTS) | `hexgrad/Kokoro-82M` | Converts English answers into audio |

**Important language limitation:** Whisper is multilingual. Kokoro-82M is an English text-to-speech model, so Voice Agent currently speaks English answers aloud only. Urdu, Punjabi and other supported input languages can still be transcribed and answered as text.

Hugging Face routes chat, speech recognition and speech generation through its Inference Providers network. Model/provider availability, credits, rate limits and pricing are controlled by Hugging Face and the selected provider. The model IDs in `config.example.json` are the defaults; verify that each model has a compatible Inference Provider enabled on its model page.

## Architecture and security

- **LLM:** Hugging Face Inference Providers using the OpenAI-compatible chat completions API.
- **Speech recognition:** Hugging Face hosted Whisper endpoint.
- **Text-to-speech:** Hugging Face hosted Kokoro endpoint.
- **Voice activity detection:** local built-in detector; microphone audio is sent to Hugging Face for transcription.
- **Backend:** Python 3.12, FastAPI and Uvicorn.
- **Frontend:** Vite application in `frontend/`.
- **Google access:** OAuth-based read-only reporting access. Google credentials remain on your Windows machine.

The Hugging Face token is read from the Windows user environment variable `HF_TOKEN`. It is never placed in the frontend, application config, or source code. Do not commit it to GitHub or paste it into chat.

The LLM only interprets language and proposes a constrained report plan. It does not receive Google credentials, execute SQL/GAQL, construct Google API URLs, or directly call Google APIs. Python validates the proposed plan and registered reporting readers retrieve the data.

**Privacy note:** chat prompts and microphone recordings used for inference are sent to Hugging Face and its selected inference provider. Do not use this hosted configuration for sensitive audio or text unless you are comfortable with the providers' applicable data policies.

## Requirements

- Windows 10/11, 64-bit.
- CPython **3.12 x64**.
- Node.js and npm (used to build the frontend).
- Internet connection.
- Hugging Face account and a fine-grained access token with **Make calls to Inference Providers** permission.
- Google Cloud OAuth Desktop application credentials for connecting Google reporting accounts.

## Hugging Face setup

### 1. Create an access token

1. Sign in at [Hugging Face](https://huggingface.co/).
2. Open [Settings → Access Tokens](https://huggingface.co/settings/tokens).
3. Create a **fine-grained** token.
4. Enable permission to **Make calls to Inference Providers**.
5. Copy the token. Treat it like a password.

A normal read-only Hub token is not sufficient if it lacks Inference Providers permission. Hugging Face inference may require purchased credits or an eligible plan. Check [Inference Providers pricing](https://huggingface.co/docs/inference-providers/pricing).

### 2. Save the token on Windows

Open PowerShell and run the following command, replacing the placeholder with your actual token:

```powershell
setx HF_TOKEN "hf_your_actual_token_here"
```

Close the PowerShell window and open a **new** one so Windows loads the new user environment variable. Do not put the token in `config.json`, `.env`, frontend code, or a GitHub commit.

To check that the variable exists without printing the secret:

```powershell
if ($env:HF_TOKEN) { "HF_TOKEN is configured" } else { "HF_TOKEN is missing" }
```

### 3. Confirm model provider availability

Open each model page and check its **Inference Providers** section:

- [Qwen/Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- [openai/whisper-large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo)
- [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M)

Qwen4-35B-A3B is the chat model. Whisper must be available for automatic speech recognition, and Kokoro must be available for text-to-speech. Availability may vary by provider and account.

## Install and run on Windows

1. Clone or download this repository.
2. Install CPython 3.12 x64 and Node.js.
3. Configure `HF_TOKEN` as described above.
4. Run `Setup.cmd` and wait for dependency installation, frontend build and automated tests.
5. Run `Start.cmd`.
6. Voice Agent checks that the token is present and opens its local interface.

No Ollama installation or local LLM download is required. Internet access is required for chat, transcription and speech generation.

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

Google Ads access may additionally require an approved Google Ads developer token and appropriate account access. The app cannot grant itself access to Google accounts or properties.

## Commands

| Command | Purpose |
|---|---|
| `Setup.cmd` | Create Python environment, install dependencies, build frontend and run tests |
| `Start.cmd` | Start Voice Agent using Hugging Face hosted models |
| `Build.cmd` | Build the frontend |
| `Credentials.cmd` | Import Google Desktop OAuth credentials |
| `Models.cmd` | Display hosted speech model setup guidance |
| `Health.cmd` | Run local readiness checks, including Hugging Face token presence |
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

The template is `config.example.json`. The default model settings are:

```json
{
  "model": "Qwen/Qwen4-35B-A3B",
  "whisper": "openai/whisper-large-v3-turbo",
  "tts_model": "hexgrad/Kokoro-82M",
  "tts_voice": "af_heart"
}
```

Existing configurations from the previous Ollama version are migrated to these hosted model defaults when loaded. The Hugging Face token is deliberately not stored in this file.

## Troubleshooting

### Hugging Face token missing

1. Run `if ($env:HF_TOKEN) { "configured" } else { "missing" }` in a new PowerShell window.
2. If missing, run `setx HF_TOKEN "hf_your_actual_token_here"`.
3. Close and reopen PowerShell, then restart Voice Agent.

### Token rejected or permission denied

Create a fine-grained token with **Make calls to Inference Providers** permission. Confirm the token has not been revoked and that the account can use the selected provider.

### Credits or rate limit reached

Check your Inference Providers usage, billing and provider limits in Hugging Face settings. Hosted inference is not guaranteed to be free.

### Model/provider unavailable

Open the model's Hugging Face page and check its Inference Providers section. A model being present on the Hub does not by itself guarantee that a hosted provider currently serves it.

### Voice input unavailable

Check that Whisper has an available automatic-speech-recognition provider and that the token can call Inference Providers. The browser sends mono 16 kHz PCM16 WAV audio to the local Voice Agent backend, which forwards it for transcription.

### No spoken answer in Urdu or Punjabi

Kokoro-82M is currently used for English speech only. The app can still transcribe and answer Urdu/Punjabi requests as text. English speech playback is available when Kokoro's provider is enabled.

### Google account or report unavailable

Confirm that the signed-in Google account has access to the relevant GA4 property, Google Ads account or AdMob publisher. Check enabled APIs, OAuth consent configuration and any required Google Ads developer token.

## Security and deployment notes

- Google API integrations are read-only reporting integrations.
- The LLM proposes a constrained plan; Pydantic validation and deterministic Python code decide which registered reporting reader can run.
- The LLM cannot directly execute Google API requests, SQL or GAQL.
- Google OAuth credentials remain on the local machine and must never be committed or exposed.
- `HF_TOKEN` is read server-side from the Windows environment and is never returned to the browser.
- Chat and audio inference requests leave the local computer and are processed by Hugging Face and its selected inference provider.
- The current application is a Windows single-user desktop/loopback application, not a public multi-user cloud service. Do not expose its local server directly to the internet. A future cloud deployment would need a separate authentication, credential-storage, session-isolation, HTTPS and production-hosting design.

## Useful links

- [Hugging Face Access Tokens](https://huggingface.co/settings/tokens)
- [Hugging Face Inference Providers](https://huggingface.co/docs/inference-providers/index)
- [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo)
- [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M)
- [Google Cloud Console](https://console.cloud.google.com/)
