"""Offline, credential-free tests for the 3-attempt Gemini 503 policy."""
from __future__ import annotations

import json
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from market_agents.retry import (
    MAX_GEMINI_ATTEMPTS, transient_gemini_error, call_with_gemini_retries,
)
from market_agents.extensions.news_sentiment import openai_compatible_llm
from market_agents.gemini import ask_json


class RetryTests(unittest.TestCase):
    def test_sdk_503_twice_then_success_three_total_calls(self):
        gateway = Mock(side_effect=[RuntimeError('503 UNAVAILABLE: high demand'),
                                    RuntimeError('503 UNAVAILABLE: high demand'), 'ok'])
        failures = []
        with patch('market_agents.retry.time.sleep') as sleep:
            value = call_with_gemini_retries(
                gateway, on_failure=lambda *args: failures.append(args))
        self.assertEqual(value, 'ok')
        self.assertEqual(gateway.call_count, MAX_GEMINI_ATTEMPTS)
        self.assertEqual([x[0] for x in failures], [1, 2])
        self.assertEqual([x[1] for x in failures], [True, True])
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [1.0, 2.0])

    def test_exhausted_503_stops_after_three(self):
        call = Mock(side_effect=RuntimeError('HTTP 503: high demand'))
        with patch('market_agents.retry.time.sleep'):
            with self.assertRaisesRegex(RuntimeError, '503'):
                call_with_gemini_retries(call)
        self.assertEqual(call.call_count, 3)

    def test_429_401_400_do_not_retry(self):
        for status in ('429 RESOURCE_EXHAUSTED', '401 UNAUTHORIZED', '400 INVALID_ARGUMENT'):
            with self.subTest(status=status):
                call = Mock(side_effect=RuntimeError(status))
                with patch('market_agents.retry.time.sleep') as sleep:
                    with self.assertRaises(RuntimeError):
                        call_with_gemini_retries(call)
                self.assertEqual(call.call_count, 1)
                sleep.assert_not_called()

    def test_structured_sdk_codes_take_precedence(self):
        error = RuntimeError('a high-demand error')
        error.code = 429
        self.assertFalse(transient_gemini_error(error))
        error.code = 503
        self.assertTrue(transient_gemini_error(error))

    def test_news_provider_retries_only_gemini_endpoint(self):
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'fake-test-key',
                                       'GEMINI_MODEL': 'fake-model'}), \
             patch('market_agents.extensions.news_sentiment.http_json',
                   side_effect=[RuntimeError('HTTP 503: high demand'),
                                RuntimeError('HTTP 503: high demand'),
                                {'choices': [{'message': {'content': '{}'}}]}]) as transport, \
             patch('market_agents.retry.time.sleep'):
            result = openai_compatible_llm([], [], 'auto', False)
        self.assertIn('choices', result)
        self.assertEqual(transport.call_count, 3)
        self.assertTrue(all('/chat/completions' in c.args[0] for c in transport.call_args_list))

    def test_schema_failure_is_not_retried_by_main_gateway(self):
        fake_module = ModuleType('google.genai')
        fake_module.types = SimpleNamespace(GenerateContentConfig=lambda **kwargs: kwargs)
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text='this is not json')
        events = []
        with patch.dict('sys.modules', {'google.genai': fake_module}), \
             patch('market_agents.retry.time.sleep') as sleep:
            with self.assertRaisesRegex(RuntimeError, 'invalid response'):
                ask_json(client, 'fake', 'system', {}, {'type': 'object'},
                         lambda event, **kw: events.append((event, kw)), 'MarketDataAgent')
        self.assertEqual(client.models.generate_content.call_count, 1)
        sleep.assert_not_called()
        self.assertTrue(any(e[0] == 'agent_output_invalid' for e in events))

    def test_main_gateway_retries_and_emits_retry_trace(self):
        fake_module = ModuleType('google.genai')
        fake_module.types = SimpleNamespace(GenerateContentConfig=lambda **kwargs: kwargs)
        client = Mock()
        client.models.generate_content.side_effect = [
            RuntimeError('503 UNAVAILABLE: high demand'),
            SimpleNamespace(text=json.dumps({'needs_volume': True, 'reason': 'test'}))]
        events = []
        with patch.dict('sys.modules', {'google.genai': fake_module}), \
             patch('market_agents.retry.time.sleep'):
            result = ask_json(client, 'fake', 'system', {},
                              {'type': 'object', 'required': ['needs_volume', 'reason'],
                               'properties': {'needs_volume': {'type': 'boolean'},
                                              'reason': {'type': 'string'}}},
                              lambda event, **kw: events.append((event, kw)),
                              'MarketDataAgent')
        self.assertTrue(result['needs_volume'])
        self.assertEqual(client.models.generate_content.call_count, 2)
        retries = [detail for event, detail in events if event == 'gemini_retry']
        self.assertEqual(len(retries), 1)
        self.assertEqual(retries[0]['attempt'], 2)
        self.assertEqual(retries[0]['max_attempts'], 3)


if __name__ == '__main__':
    unittest.main()
