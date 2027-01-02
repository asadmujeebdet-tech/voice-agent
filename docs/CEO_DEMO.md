# CEO demo script (7 minutes)

## Opening (30 seconds)
"This is Voice Agent: a voice-first analytics assistant for our apps.
It answers GA4, AdMob and Google Ads questions in English and Urdu,
by voice or text. It is read-only, and it cannot invent numbers —
every figure is fetched from Google and verified before it is shown
or spoken. Today it runs on a local model at zero API cost; with
approval we switch one config line to a paid API for sharper
conversation, with the same safety checks."

## Live demo sequence
1. **Counter-question (human behaviour)**
   Ask: "How is the app doing?"
   It asks back: which app, users or earnings — with tappable choices.
   Tap "Voice Changer · users".
2. **GA4 depth**
   Ask: "Active users in Voice Changer in 2024."
   Point out source, property, date range and fetched time on the card.
3. **Funnel insight**
   Ask: "Drop from SplashActivity to MainLandingActivity yesterday."
   Show step-by-step drop-off and the biggest leak.
4. **Version breakdown**
   Ask: "Users by app version last 28 days."
5. **AdMob, multiple accounts**
   Ask: "AdMob revenue?" — it counter-questions: all accounts or one,
   which period. Choose all accounts, last 7 days.
6. **Google Ads vs earnings**
   Ask: "Google Ads spend last 7 days." Note sources/currencies are
   never blended.
7. **Urdu**
   Ask (voice or text): "کل کتنے فعال صارفین تھے؟" or
   "AdMob ki kamai kal kitni thi?"
8. **Anti-hallucination proof**
   Ask something unsupported, e.g. "Which prank sound is most used?"
   It says honestly that no such event exists in GA4 instead of
   inventing a ranking. Mention the evidence checker and its tests.

## Numbers to quote
- 170 automated tests passing; deterministic eval set of real
  English/Urdu/Roman-Urdu questions scored in CI (threshold 85%).
- Local model cost today: $0. Paid API later: config switch only.
- Read-only Google access; credentials stay on the user's machine;
  API key (future) only in an environment variable.

## Ask
Approval to (1) pilot with the analytics team, (2) enable a paid
API key for the planner/conversation layer, and (3) add app-side
event tracking (e.g. prank_sound_play with sound_name) so feature
questions become answerable.

## If something fails live
Type the question instead of speaking. Every answer shows its
source and period; clarification chips recover ambiguity in one tap.
