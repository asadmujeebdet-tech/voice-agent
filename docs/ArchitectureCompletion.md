# Changes from phase-1-google-access

The source snapshot was f9cd50a5c63069bca4e67c41f3e3dffedb12e9ea. This archive can be used independently from the Git checkout.

- Setup builds missing assets before running the UI tests. The release includes the production frontend. The Windows readiness marker is versioned to detect older installations without WebSocket support.
- A native desktop file picker imports the OAuth client. The server stores the client and separate grants with DPAPI. Each sign-in has independent state and a PKCE verifier. Reconnects preserve existing refresh grants for the same verified subject when Google omits a new one. A successful login launches discovery for that identity in the background.
- The GA4 reader, Admin discovery, historical and realtime tools are registered. Network, mediation and Ads use separate fixed report templates. GA4 period active users and sessions are queried separately. Restrictions, partial failures and empty selections do not turn into fabricated zeroes.
- The router extracts safe fields and sends unfamiliar phrasing to Ollama for a validated JSON plan. Language, explicit periods, limits and literal entity references are checked. A separate local explanation path has no access to reporting tools or account results.
- WebSocket negotiation uses a typed FastAPI socket and a pinned WebSocket transport. Voice and text share tab context, scope and language. Dictation provides a separate path for transcript correction. Input level, selected microphone, text fallback and clarification responses are visible in the UI.
- Multi-account requests group rows by source and currency, use shared IDs once, and display per-account results and incomplete coverage. GA4 active users are never summed across properties. The account picker shows identities and reporting IDs.
- A bounded RAM cache replaces the disk-backed report cache. GA4 Realtime bypasses caching. Existing local configuration and encrypted grants remain independent of the extracted code.
