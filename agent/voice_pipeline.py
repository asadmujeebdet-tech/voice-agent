"""Pipecat-compatible adapter for the existing local WebSocket voice pipeline."""

import importlib.util


def pipecat_available():
    return importlib.util.find_spec("pipecat") is not None


class VoicePipeline:
    def __init__(self, service):
        self.service = service

    def status(self):
        return "available" if pipecat_available() else "compatibility-adapter"
