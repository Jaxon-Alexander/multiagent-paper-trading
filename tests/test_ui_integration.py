"""Verify UI wiring without importing Streamlit or contacting external services."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from ui.runner import run_analysis


class StreamlitIntegrationTests(TestCase):
    def test_live_ui_runs_default_sentiment_without_news_checkbox(self):
        orchestrator = Mock()
        orchestrator.events = [{'event': 'fake_event'}]
        orchestrator.sentiment_statuses = {'QQQ': 'OK', 'SQQQ': 'STALE'}
        orchestrator.analyze.return_value = {'symbols': {'QQQ': {}, 'SQQQ': {}}}
        with (patch('ui.runner.MultiAgentOrchestrator', return_value=orchestrator) as factory,
              patch('ui.runner.save_trace', return_value='test-trace.json')):
            result = run_analysis(['QQQ', 'SQQQ'], live=True, days=125)
        factory.assert_called_once_with(demo=False)
        self.assertTrue(result['news_enabled'])
        self.assertEqual(result['news_statuses'], {'QQQ': 'OK', 'SQQQ': 'STALE'})
        self.assertEqual(result['trace_path'], 'test-trace.json')

    def test_demo_ui_remains_offline(self):
        orchestrator = Mock()
        orchestrator.events = []
        orchestrator.sentiment_statuses = {}
        orchestrator.analyze.return_value = {'symbols': {'QQQ': {}}}
        with (patch('ui.runner.MultiAgentOrchestrator', return_value=orchestrator) as factory,
              patch('ui.runner.save_trace', return_value='test-trace.json')):
            result = run_analysis(['QQQ'], live=False)
        factory.assert_called_once_with(demo=True)
        self.assertFalse(result['news_enabled'])

    def test_ui_no_longer_has_news_enable_checkbox_or_flag(self):
        app = (Path(__file__).resolve().parents[1] / 'ui' / 'app.py').read_text(encoding='utf-8')
        self.assertNotIn('Enable News & Sentiment agent', app)
        self.assertNotIn('news=use_news', app)
