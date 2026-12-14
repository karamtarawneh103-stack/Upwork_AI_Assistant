import json
import tempfile
import unittest
from pathlib import Path

from opportunity_core import OpportunityStore, classify_job_source, evaluate_opportunity, load_profile, save_profile


class OpportunityCoreTests(unittest.TestCase):
    def test_only_current_session_live_job_ids_are_classified_as_upwork(self):
        self.assertEqual(classify_job_source({"id": "live-1"}, {"live-1"}),
                         ("upwork_live", "live-1"))
        with self.assertRaises(ValueError):
            classify_job_source({"id": "invented-1"}, {"live-1"})

    def test_user_entered_job_must_be_explicitly_local(self):
        self.assertEqual(classify_job_source({"source": "local"}, set()),
                         ("user_local", None))
        with self.assertRaises(ValueError):
            classify_job_source({"source": "sample"}, set())

    def test_profit_is_unavailable_when_fee_or_cost_is_missing(self):
        result = evaluate_opportunity(
            {"required_skills": [], "requirements_complete": True, "budget": 100},
            [{"id": "m1", "available": True, "skills": []}],
        )
        self.assertIsNone(result["expected_profit"])
        self.assertEqual(result["status"], "conditional")

    def test_unproven_skill_does_not_count_as_coverage(self):
        result = evaluate_opportunity(
            {"required_skills": ["network design"], "requirements_complete": True},
            [{"id": "m1", "available": True,
              "skills": [{"name": "network design", "status": "unverified"}]}],
        )
        self.assertEqual(result["uncovered_requirements"], ["network design"])
        self.assertEqual(result["status"], "not_feasible")

    def test_plain_skill_strings_are_not_assumed_proven(self):
        result = evaluate_opportunity(
            {"required_skills": ["network design"], "requirements_complete": True},
            [{"id": "m1", "available": True, "skills": ["network design"]}],
        )
        self.assertEqual(result["uncovered_requirements"], ["network design"])

    def test_incomplete_member_costs_do_not_default_to_zero(self):
        result = evaluate_opportunity(
            {"required_skills": [], "requirements_complete": True, "budget": 500,
             "platform_fee": 50},
            [{"id": "m1", "available": True, "skills": []},
             {"id": "m2", "available": True, "skills": []}],
            costs={"m1": 100},
        )
        self.assertIsNone(result["estimated_cost"])
        self.assertIsNone(result["expected_profit"])

    def test_complete_cost_inputs_can_calculate_profit(self):
        result = evaluate_opportunity(
            {"required_skills": [], "requirements_complete": True, "budget": 500,
             "execution_cost": 100, "platform_fee": 50},
            [],
        )
        self.assertEqual(result["expected_profit"], 350)
        self.assertEqual(result["status"], "feasible")

    def test_profile_save_and_load(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profile.json"
            value = {"headline": "Verified headline"}
            save_profile(path, value)
            self.assertEqual(load_profile(path)["headline"], "Verified headline")

    def test_learning_requires_provenance_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            store = OpportunityStore(Path(directory) / "opportunities.json")
            with self.assertRaises(ValueError):
                store.record_outcome({"outcome": "won"})
            store.record_outcome({"job_id": "job-123", "source_reference": "local-contract-123", "outcome": "won"})
            saved = json.loads((Path(directory) / "opportunities.json").read_text(encoding="utf-8"))
            self.assertTrue(saved["learning_events"][0]["user_attested"])
            self.assertFalse(saved["learning_events"][0]["verified_source"])


if __name__ == "__main__":
    unittest.main()
