import json
import unittest
from pathlib import Path

from memory.acceptance import CASES, run_acceptance


class IndependentAcceptanceTests(unittest.TestCase):
    def test_twenty_two_cases_all_pass(self):
        results = run_acceptance()
        failures = [item for item in results if not item["ok"]]
        self.assertEqual(len(CASES), 22)
        self.assertEqual(len(results), 22)
        self.assertEqual(failures, [])

    def test_ids_are_unique_and_result_is_serializable(self):
        results = run_acceptance()
        ids = [item["id"] for item in results]
        self.assertEqual(len(ids), len(set(ids)))
        json.dumps(results, ensure_ascii=False)

    def test_committed_fixture_matches_current_interface_results(self):
        path = Path(__file__).resolve().parents[1] / "test-fixtures/memory-acceptance-22.json"
        committed = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(committed, run_acceptance())
        self.assertEqual(len(committed), 22)
        self.assertTrue(all(item["ok"] for item in committed))


if __name__ == "__main__":
    unittest.main()
