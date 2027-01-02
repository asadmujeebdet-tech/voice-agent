"""Bounded per-session dialogue state with explicit slot merging."""

from dataclasses import dataclass, field
from time import monotonic


@dataclass
class TurnState:
    plan: dict = field(default_factory=dict)
    asked: int = 0
    pending: str = ""
    original: str = ""
    slots: dict = field(default_factory=dict)
    touched: float = field(default_factory=monotonic)


class Dialogue:
    MAX_QUESTIONS = 2
    TTL_SECONDS = 1800

    def __init__(self):
        self.sessions = {}

    def state(self, key):
        now = monotonic()
        if key not in self.sessions and len(self.sessions) >= 80:
            self.sessions.pop(next(iter(self.sessions)), None)
        old = self.sessions.get(key)
        if old and now - old.touched > self.TTL_SECONDS:
            self.sessions.pop(key, None)
        state = self.sessions.setdefault(key, TurnState())
        state.touched = now
        return state

    def begin(self, key, question, plan=None):
        st = self.state(key)
        st.original = question[:1200]
        st.asked = 0
        st.pending = ""
        st.slots = {}
        st.plan = plan.copy() if isinstance(plan, dict) else {}
        return st

    def merge(self, key, plan):
        st = self.state(key)
        if plan:
            st.slots.update({k: v for k, v in plan.items() if v not in (None, "")})
            st.plan.update({k: v for k, v in plan.items() if v not in (None, "")})
        return st

    def clarify(self, key, slot, language="en", choices=None, question=None):
        st = self.state(key)
        if st.asked >= self.MAX_QUESTIONS:
            st.pending = ""
            return {
                "type": "clarification",
                "slot": slot,
                "question": "I still cannot identify a safe report. I will not guess the metric or data source. Choose a report from the controls or rephrase your question.",
                "choices": [],
                "exhausted": True,
            }
        st.asked += 1
        st.pending = slot
        prompts = {
            "source": {
                "en": "Which source should I use: AdMob earnings or GA4 revenue?",
                "ur": "کون سا ذریعہ استعمال کروں: AdMob آمدنی یا GA4 revenue؟",
                "pa": "ਕਿਹੜਾ ਸਰੋਤ ਵਰਤਾਂ: AdMob ਕਮਾਈ ਜਾਂ GA4 revenue؟",
            },
            "metric": {
                "en": "Which metric should I check: spend, conversions, users or CTR?",
                "ur": "کون سا میٹرک دیکھنا ہے: خرچ، conversions، users یا CTR؟",
                "pa": "ਕਿਹੜਾ ਮੈਟ੍ਰਿਕ ਵੇਖਾਂ: ਖਰਚਾ, conversions, users ਜਾਂ CTR؟",
            },
            "account": {
                "en": "Which account should I use? Choose one or say all accounts.",
                "ur": "کون سا اکاؤنٹ استعمال کروں؟ ایک منتخب کریں یا تمام اکاؤنٹس کہیں۔",
                "pa": "ਕਿਹੜਾ ਖਾਤਾ ਵਰਤਾਂ? ਇੱਕ ਚੁਣੋ ਜਾਂ ਸਾਰੇ ਖਾਤੇ ਕਹੋ।",
            },
            "period": {
                "en": "What date range should I use?",
                "ur": "کون سی تاریخوں کی مدت استعمال کروں؟",
                "pa": "ਕਿਹੜੀ ਤਾਰੀਖ ਦੀ ਮਿਆਦ ਵਰਤਾਂ؟",
            },
            "entity": {
                "en": "Which app or campaign do you mean? Please give its exact name.",
                "ur": "کس app یا campaign کی بات کر رہے ہیں؟ درست نام بتائیں۔",
                "pa": "ਕਿਹੜੀ app ਜਾਂ campaign ਦੀ ਗੱਲ ਹੈ? ਸਹੀ ਨਾਮ ਦੱਸੋ।",
            },
        }
        if st.asked > self.MAX_QUESTIONS:
            st.pending = ""
            return {
                "type": "clarification",
                "slot": slot,
                "question": "I still need a precise source, account or metric. Please use the report controls.",
                "choices": [],
            }
        localized = question or prompts.get(slot, {}).get(
            language, prompts.get(slot, {}).get("en", "Please clarify.")
        )
        return {
            "type": "clarification",
            "slot": slot,
            "question": localized,
            "choices": choices or [],
        }

    def answer(self, key, value):
        st = self.state(key)
        slot = st.pending
        if slot:
            st.slots[slot] = value
            st.pending = ""
        return st

    def clear(self, key):
        self.sessions.pop(key, None)
