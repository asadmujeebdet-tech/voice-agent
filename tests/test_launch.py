from unittest import TestCase
from unittest.mock import Mock, patch

from agent.launch import prepare


class Launch(TestCase):
    def test_ready_when_token_is_configured(self):
        planner = Mock()
        planner.status.return_value = "Ready"
        self.assertEqual(prepare(planner), "Ready")
        planner.status.assert_called_once_with()

    def test_reports_missing_token(self):
        planner = Mock()
        planner.status.return_value = "Missing HF_TOKEN"
        self.assertEqual(prepare(planner), "Missing HF_TOKEN")

    @patch("agent.launch.serve_ui")
    @patch("agent.launch.Planner")
    @patch("agent.launch.settings")
    def test_main_does_not_start_local_model(self, settings, planner_class, serve_ui):
        from agent.launch import main
        planner = planner_class.return_value
        planner.status.return_value = "Ready"
        main()
        planner.client.close.assert_called_once_with()
        serve_ui.assert_called_once_with()
        planner_class.assert_called_once_with(settings.return_value)

