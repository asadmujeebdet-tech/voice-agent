# Voice Agent — product summary

Voice-first, read-only marketing analytics assistant for app teams.

## Who it serves
Analysts and founders who need GA4, AdMob and Google Ads answers
without opening three dashboards — in English or Urdu, by voice.

## Account topology
Multiple Google Ads accounts, multiple AdMob accounts, one GA4
property. GA4 is never asked about; AdMob/Ads ambiguity triggers one
counter-question with real account choices.

## Safety model
- Read-only Google scopes; no write tools exist.
- Typed tool per source with metric/group/action allowlists.
- Model chooses tools and fills slots only; deterministic Python
  readers fetch data; evidence verifier strips unverified figures.
- Editable prompts/ for tone and examples; safety enforced in code.
- Local LLM by default; paid API via config + environment key.

## Languages
English and Urdu (script and Roman Urdu): questions, counter-
questions, answers, and voice (Whisper STT + Piper TTS voices).

## Quality gates
- Unit/integration test suite (170 tests).
- Deterministic eval harness: evals/questions.json scored by
  evals/run_evals.py, CI threshold 85%.

## Roadmap after approval
Paid API planner, LiveKit-grade streaming voice if multi-user,
app-side feature event tracking, team pilot and feedback loop.
