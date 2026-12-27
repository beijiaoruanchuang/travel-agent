import unittest

from memory.acceptance import CASES, run_acceptance


class IndependentAcceptanceTests(unittest.TestCase):
    def test_twenty_two_cases_all_pass(self):
        results = run_acceptance()
        failures = [item for item in results if not item["ok"]]
        self.assertEqual(len(CASES), 22)
        self.assertEqual(len(results), 22)
        self.assertEqual(failures, [])

    def test_ids_are_unique_and_result_is_serializable(self):
        import json

        results = run_acceptance()
        ids = [item["id"] for item in results]
        self.assertEqual(len(ids), len(set(ids)))
        json.dumps(results, ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
