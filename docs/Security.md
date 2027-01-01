# Security and data handling

## Trust boundary

This is a single-user Windows application. Run it under your own account on a trusted workstation. Use a dedicated Google project and restrict the connected users to read-only roles. Use a trusted browser profile without untrusted extensions. Do not expose ports 8765 or 11434 to your network or put this service behind a tunnel. Do not run concurrent instances or grant untrusted people access to the same Windows profile.

FastAPI binds to 127.0.0.1. It checks the host, API origin and custom header, disables cross-origin sharing and documentation routes, and sets no-store, framing and content restrictions. A random single-use launch value is passed in the URL fragment and immediately removed. It is exchanged for a process-specific HttpOnly SameSite Strict session cookie scoped to /api. Do not share the link. Cookies on a loopback hostname are not isolated by port. Other local services, extensions, malware, process inspection, browser history or a compromised Windows profile can defeat this boundary. Close all tabs and stop the server before leaving the workstation. The local HTTP connection relies on OS isolation.

## Credential storage

The OAuth client and separate per-identity records are encrypted using [user-scope Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) under %LOCALAPPDATA%\VoiceAgent\vault. Identity filenames are derived from Google subject identifiers. Refresh tokens, granted scopes and verified emails are in those encrypted records. Access tokens are held in process memory. No plaintext fallback is provided. DPAPI does not protect against malicious code running as the signed-in user.

Credentials.cmd accepts a Desktop JSON path. No Google Ads developer token is requested, stored or sent; Google Ads API access is controlled by the Cloud project that owns the OAuth client. Keep downloads outside the project, secure the original JSON separately and never post it in chat or a support ticket. The UI receives account display details and opaque selection keys, never Google access tokens, refresh tokens, developer tokens or client secrets. The OAuth code is handled by the backend before redirecting to a standalone status page. Access logging is disabled. Do not enable HTTP debug logs, upload browser traces or share callback URLs.

## Local processing

Questions and short-term plan context go to the local Ollama instance only. Use a trusted local model with cloud functionality disabled in Ollama. Google receives OAuth, discovery and reporting requests. Python and npm installers and Models.cmd contact package or model registries. Once installed, inference uses local files. Review licenses and sources before loading voice or model weights. Piper is installed separately by pip. Review its [GPL terms](https://github.com/OHF-Voice/piper1-gpl) and each voice model card before redistribution.

The browser and local server retain audio, chat history and validated report results in memory. The process cache is limited to 256 entries or 32 MiB. Diagnostics can clear it. The app stores discovered resource metadata in accounts.json and aliases and groups in catalog.json under the local Windows profile. These files rely on the profile’s filesystem permissions. Older releases may have left a reports.sqlite3 file and associated sidecars. This release never accesses or deletes those files. Keep them private.

The latest 30 successful answers are retained in the tab. The backend retains the last validated plan per session for follow-ups, evicting idle plans after 30 minutes on a subsequent request and limiting the cache to 40 sessions. Clearing history clears backend plan context and dialogue slots; use the separate cache action to remove report snapshots. A browser reload clears tab history. Other tabs keep their own rendered answers. OS paging, browser recovery, external screen recording, input methods and logs of independently operated software are outside application control.

Reporting code issues fixed discovery reads and report searches. Google uses POST for several read methods. OAuth consent, refresh and revocation are separate from reporting. There are no Google product mutation routes. The Ads OAuth scope itself is broad, so protecting the Google grant and assigning read-only Google Ads roles is essential.

## Removal or incident response

1. Revoke each identity using Google Accounts or the Google account connections page. Confirm that revoking the dedicated project's grants will not disrupt another client.
2. Stop the server, close related tabs and revoke or rotate exposed credentials at their source. Remove any separate copies of downloaded secrets under your control.
3. To uninstall, after confirming no needed local settings or model files remain, remove the extracted folder and %LOCALAPPDATA%\VoiceAgent. Removing local files alone does not revoke consent.
