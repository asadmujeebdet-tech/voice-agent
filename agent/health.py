"""Local readiness checks. No Google requests or credential output."""

import importlib
import platform
import sys

from .auth import Vault
from .core import ROOT, settings
from .planner import Planner
from .speech import Piper, Whisper


def main():
    cfg = settings()
    issues = []

    def check(title, ok, hint):
        print(("PASS  " if ok else "CHECK ") + title + ("" if ok else " - " + hint))
        if not ok:
            issues.append(title)

    print(platform.system(), platform.machine(), platform.python_version())
    check("Python", sys.version_info[:2] == (3, 12), "Use CPython 3.12 x64")
    for name in (
        "fastapi",
        "uvicorn",
        "websockets",
        "httpx",
        "faster_whisper",
        "piper_tts",
        "onnxruntime",
        "win32crypt",
    ):
        try:
            importlib.import_module(name)
        except Exception:
            check(name, False, "Run Setup.cmd under Windows x64")
        else:
            check(name, True, "")
    check(
        "Production UI",
        (ROOT / "frontend" / "dist" / "index.html").is_file(),
        "Run Build.cmd",
    )
    status = Planner(cfg).status()
    check("Hugging Face Qwen " + cfg.model, status == "Ready", status)
    check("Hugging Face Whisper " + cfg.whisper, Whisper(cfg).ready(), "Set HF_TOKEN")
    voices = sorted(Piper(cfg).available())
    check(
        "Kokoro English voice " + ", ".join(voices),
        bool(voices),
        "Set HF_TOKEN and check Inference Providers access",
    )
    vault = Vault()
    check(
        "OAuth client",
        bool(vault.get("client")),
        "Use Google Accounts > Sign in with Google",
    )
    check("Google identity", bool(vault.ids()), "Connect in Google Accounts")
    print("File checks do not guarantee inference or Google access.")
    return int(bool(issues))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        print("Check config.json and your Windows DPAPI profile.")
        sys.exit(2)
