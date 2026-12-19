import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from workflow.crisis import compare_interventions
from utils.llm_client import LLMClient


SCENARIO = Path(__file__).resolve().parents[1] / "examples" / "crisis-scenario.json"


class CrisisTests(unittest.TestCase):
    def test_common_shocks_replan_scope_and_staffing(self):
        result = compare_interventions(json.loads(SCENARIO.read_text()))
        self.assertEqual(result["baseline"]["finish_day"], 8)
        self.assertEqual(result["post_crisis"], {"budget": 95, "deadline": 12, "workers": 1})
        committed = result["strategies"]["maintain_commitments"]
        replanned = result["strategies"]["replan"]
        self.assertEqual(committed["finish_day"], 15)
        self.assertEqual(committed["budget_overrun"], 25)
        self.assertEqual(replanned["finish_day"], 12)
        self.assertEqual(replanned["budget_overrun"], 0)
        self.assertEqual(replanned["deferred"], ["dashboard"])
        self.assertEqual(replanned["critical_path_days"], 10)
        self.assertEqual({item["worker"] for item in replanned["schedule"]}, {1})

    def test_rejects_dependency_cycles(self):
        scenario = json.loads(SCENARIO.read_text())
        scenario["tasks"][0]["dependencies"] = ["integration"]
        with self.assertRaises(ValueError):
            compare_interventions(scenario)

    @patch("utils.llm_client.OpenAI")
    def test_empty_model_response_is_retried(self, openai):
        call = openai.return_value.chat.completions.create
        call.side_effect = [
            SimpleNamespace(choices=[]),
            SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Recovered"))]),
        ]
        client = LLMClient("https://example.invalid", "mock-key", "mock-model")
        self.assertEqual(client.chat([]), "Recovered")
        self.assertEqual(call.call_count, 2)
