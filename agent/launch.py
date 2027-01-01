"""Interactive Windows launcher. Setup remains usable without a local model."""

import os
import subprocess
import time
import webbrowser
from pathlib import Path

from .core import settings
from .planner import Planner
from .server import main as serve_ui

DOWNLOAD = "https://ollama.com/download/windows"
HOST = "127.0.0.1:11434"


def executable():
    # The current folder is never searched for an installer or CLI.
    candidates = []
    if os.getenv("LOCALAPPDATA"):
        candidates.append(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Ollama")
    candidates.extend(Path(p.strip('"')) for p in os.get_exec_path() if p)
    for folder in candidates:
        if not folder.is_absolute() or folder.resolve() == Path.cwd().resolve():
            continue
        cli = folder / "ollama.exe"
        if cli.is_file():
            return str(cli)
    return None


def yes(question):
    return input(question + " [Y/N] ").strip().lower() in {"y", "yes"}


def prepare(planner):
    state = planner.status()
    if state in ("Ready", "Remote models blocked"):
        return state
    cli = executable()
    if not cli and state == "Offline":
        print("Ollama is missing. Official Windows download:", DOWNLOAD)
        if yes("Open the official download page now?"):
            webbrowser.open(DOWNLOAD)
            print("Choose Download manually for Windows and run OllamaSetup.exe.")
            input("After installation finishes, return here and press Enter. ")
            cli = executable()
            state = planner.status()
    env = {**os.environ, "OLLAMA_HOST": HOST, "OLLAMA_NO_CLOUD": "1"}
    if state == "Offline" and cli:
        print("Starting Ollama locally...")
        # The CLI remains available for later launches. Do not stop an existing server.
        subprocess.Popen(
            [cli, "serve"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for _ in range(30):
            time.sleep(1)
            state = planner.status()
            if state != "Offline":
                break
    if state == "Model missing" and cli:
        tag = planner.cfg.model
        if tag != "qwen3:4b":
            print("Install your configured local model in Ollama:", tag)
        elif yes("Download the local Qwen3 4B model now (about 2.5 GB)?"):
            result = subprocess.run([cli, "pull", "qwen3:4b"], env=env, check=False)
            if result.returncode:
                print(
                    "Download interrupted. Check the connection and disk space, then retry Start.cmd."
                )
            state = planner.status()
    return state


def main():
    planner = Planner(settings())
    try:
        state = prepare(planner)
        print("Ollama:", state)
        if state != "Ready":
            print(
                "Free-form interpretation is limited. Direct reports and recognized requests still work. Retry Start.cmd after setup."
            )
    except (EOFError, OSError) as exc:
        print(
            "Ollama setup was interrupted.",
            type(exc).__name__,
            "Opening direct reporting mode.",
        )
    finally:
        planner.client.close()
    serve_ui()


if __name__ == "__main__":
    main()
