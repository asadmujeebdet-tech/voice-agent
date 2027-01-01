"""Windows launcher for the Hugging Face hosted inference version."""

from .core import settings
from .planner import Planner
from .server import main as serve_ui


def main():
    planner = Planner(settings())
    state = planner.status()
    planner.client.close()
    print("Hugging Face inference:", state)
    if state != "Ready":
        print("Set the HF_TOKEN environment variable before using chat and voice.")
        print("Direct Google reports remain available where possible.")
    serve_ui()


if __name__ == "__main__":
    main()
