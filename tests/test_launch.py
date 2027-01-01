from unittest import TestCase
from unittest.mock import patch

from agent.launch import main


class Launch(TestCase):
    @patch("agent.launch.serve_ui")
    @patch("agent.launch.Planner")
    def test_missing_token_still_allows_direct_reporting(self, planner_cls, serve_ui):
        planner_cls.return_value.status.return_value = "Token missing"
        main()
        planner_cls.return_value.client.close.assert_called_once()
        serve_ui.assert_called_once()
