from unittest import TestCase
from unittest.mock import Mock, patch

from agent.launch import prepare


class Launch(TestCase):
    def setUp(self):
        self.planner = Mock()
        self.planner.cfg.model = "qwen3:4b"
        for path in (
            "executable",
            "subprocess.Popen",
            "subprocess.run",
            "webbrowser.open",
            "time.sleep",
            "yes",
        ):
            mocker = patch("agent.launch." + path)
            setattr(self, path.split(".")[-1], mocker.start())
            self.addCleanup(mocker.stop)
        self.executable.return_value = "ollama.exe"
        self.run.return_value.returncode = 0

    def test_already_running(self):
        self.planner.status.return_value = "Ready"
        self.assertEqual(prepare(self.planner), "Ready")
        self.Popen.assert_not_called()
        self.run.assert_not_called()

    def test_fresh_windows(self):
        self.planner.status.side_effect = [
            "Offline",
            "Offline",
            "Model missing",
            "Ready",
        ]
        self.executable.side_effect = [None, "ollama.exe"]
        self.yes.return_value = True
        with patch("builtins.input", return_value=""):
            self.assertEqual(prepare(self.planner), "Ready")
        self.open.assert_called_once_with("https://ollama.com/download/windows")
        self.assertEqual(self.Popen.call_args.args[0], ["ollama.exe", "serve"])
        self.assertEqual(
            self.Popen.call_args.kwargs["env"]["OLLAMA_HOST"], "127.0.0.1:11434"
        )
        self.assertEqual(self.run.call_args.args[0], ["ollama.exe", "pull", "qwen3:4b"])

    def test_skip_install(self):
        self.planner.status.return_value = "Offline"
        self.executable.return_value = None
        self.yes.return_value = False
        self.assertEqual(prepare(self.planner), "Offline")
        self.open.assert_not_called()
        self.Popen.assert_not_called()

    def test_skip_download(self):
        self.planner.status.return_value = "Model missing"
        self.yes.return_value = False
        self.assertEqual(prepare(self.planner), "Model missing")
        self.run.assert_not_called()

    def test_remote_model_blocked(self):
        self.planner.status.return_value = "Remote models blocked"
        self.assertEqual(prepare(self.planner), "Remote models blocked")
        self.run.assert_not_called()
