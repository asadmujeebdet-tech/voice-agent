"""Launch the desktop app without starting or downloading a local LLM."""

from .core import settings
from .planner import Planner
from .server import main as serve_ui


def prepare(planner):
    """Return provider configuration status without making a billable request."""
    return planner.status()


def main():
    planner = Planner(settings())
    try:
        state = prepare(planner)
        print("Hugging Face inference:", state)
        if state != "Ready":
            print("Set HF_TOKEN with Inference Providers permission, then restart Voice Agent.")
    finally:
        planner.client.close()
    serve_ui()


if __name__ == "__main__":
    main()
