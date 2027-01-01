"""Interactive, terminal-only setup. No client file is copied into the project."""

import json
import shutil
import sys
from pathlib import Path

from .auth import Vault
from .core import HOME, ROOT, settings, Problem


def choose_desktop_client():
    """Selected credentials stay in native Python, never in a browser request."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        try:
            root.withdraw()
            root.attributes("-topmost", True)
            selected = filedialog.askopenfilename(
                parent=root,
                title="Choose Google Desktop OAuth JSON",
                filetypes=[("Desktop OAuth client", "*.json")],
            )
        finally:
            root.destroy()
    except Exception:
        raise Problem(
            "Close Voice Agent and use Credentials.cmd once to import the Desktop OAuth JSON."
        ) from None
    if not selected:
        return None
    try:
        path = Path(selected)
        if path.stat().st_size > 20000:
            raise ValueError
        data = json.loads(path.read_text(encoding="utf-8-sig"))["installed"]
        return {k: data[k] for k in ("client_id", "client_secret")}
    except (OSError, ValueError, TypeError, KeyError):
        raise Problem(
            "Choose the original Desktop app OAuth JSON from Google Cloud."
        ) from None


def main():
    HOME.mkdir(parents=True, exist_ok=True)
    if not (HOME / "config.json").exists():
        shutil.copyfile(ROOT / "config.example.json", HOME / "config.json")
    if sys.argv[1] == "init":
        return
    if sys.argv[1] == "models":
        print("Speech models are hosted through Hugging Face Inference Providers.")
        print("Set HF_TOKEN with Inference Providers permission, then restart Voice Agent.")
        print("Whisper handles speech input; Kokoro currently speaks English.")
        return
    vault = Vault()
    path = (
        input("Google Desktop client JSON file path (Enter to keep existing): ")
        .strip()
        .strip('"')
    )
    if path:
        client = json.loads(Path(path).read_text("utf-8-sig"))["installed"]
        if (
            not client["client_id"].endswith(".apps.googleusercontent.com")
            or not client["client_secret"]
        ):
            raise ValueError
        if (
            vault.ids()
            and (vault.get("client") or {}).get("client_id") != client["client_id"]
        ):
            print("Disconnect all identities before switching OAuth clients.")
            sys.exit(1)
        vault.save("client", {k: client[k] for k in ["client_id", "client_secret"]})
    print(
        "Saved OAuth client in Windows DPAPI. Secure your original JSON and restart Voice Agent."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print(
            "Setup failed. Check file type, Windows profile, dependency installation or download access."
        )
        sys.exit(1)
