"""Explicit opt-in integration checks. Never prints metrics, identity IDs or credentials."""

import argparse
import sys
import tempfile
from pathlib import Path

from agent.analytics import analyze
from agent.auth import Vault
from agent.core import Plan, Problem, periods, settings
from agent.server import Service


def main():
    parser = argparse.ArgumentParser()
    for key in ["windows", "ollama", "google", "voice"]:
        parser.add_argument("--" + key, action="store_true")
    args = parser.parse_args()
    if not any(vars(args).values()):
        parser.error("Select checks explicitly")
    s = Service(settings())
    failed = []

    def test(label, fn):
        try:
            if not fn():
                raise Problem("Unexpected or empty result.")
            print("PASS", label)
        except Exception as e:
            print(
                "CHECK", label, str(e) if isinstance(e, Problem) else type(e).__name__
            )
            failed.append(label)

    def windows():
        with tempfile.TemporaryDirectory() as tmp:
            vault = Vault()
            vault.folder = Path(tmp)
            vault.save("client", "roundtrip-check")
            return (
                b"roundtrip-check" not in vault.file("client").read_bytes()
                and vault.get("client") == "roundtrip-check"
            )

    if args.windows:
        test("DPAPI round trip", windows)
    if args.ollama:

        def plan():
            p = s.planner.plan("What was my total Google Ads spend yesterday?")
            return (p.tool, p.metric, p.period) == ("ads", "spend", "yesterday")

        test("Local structured planning", plan)
    if args.voice:
        test("Whisper files", s.stt.ready)

        def whisper():
            import numpy as np
            from faster_whisper import WhisperModel

            model = WhisperModel(
                str(s.stt.path),
                local_files_only=True,
                device="cpu",
                compute_type="int8",
                cpu_threads=2,
            )
            segments, _ = model.transcribe(
                np.zeros(16000, dtype=np.float32), language="en", beam_size=1
            )
            list(segments)
            return True

        if s.stt.ready():
            test("Whisper inference on silence", whisper)
        voices = s.tts.available()
        test("Voice files", lambda: bool(voices))
        for lang, sentence in {
            "en": "Local voice check.",
            "ur": "آواز کی جانچ",
            "pa": "ਆਵਾਜ਼ ਦੀ ਜਾਂਚ",
            "hi": "आवाज़ की जाँच",
            "ar": "اختبار الصوت",
            "de": "Sprachtest",
            "fr": "Test de voix",
            "es": "Prueba de voz",
        }.items():
            if lang in voices:
                test("Piper " + lang, lambda: len(s.tts.speak(sentence, lang)) > 44)
    if args.google:
        s.refresh()
        test("Google resource discovery", lambda: bool(s.inventory))
        for n, issues in enumerate(s.errors.values()):
            if issues:
                print("CHECK discovery for identity", n + 1, "in Google Accounts")
                failed.append("discovery")
        for index, r in enumerate(s.inventory):
            for tool in ["ga4", "realtime"] if r.source == "ga4" else [r.source]:

                def report():
                    p = Plan(
                        tool=tool,
                        metric={
                            "ga4": "events",
                            "realtime": "users",
                            "ads": "spend",
                            "admob": "revenue",
                        }[tool],
                        period="now" if tool == "realtime" else "yesterday",
                    )
                    window = None if tool == "realtime" else periods(p, r.zone)[0]
                    batch = s.registry.read(p, r, window)
                    if not batch.rows:
                        print(
                            "NO ROWS",
                            tool,
                            index + 1,
                            "request succeeded, data unverified",
                        )
                    else:
                        analyze(batch, r, p, window)
                    return True

                test(f"{tool} request {index + 1}", report)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
