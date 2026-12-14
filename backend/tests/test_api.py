import unittest

from fastapi.testclient import TestClient

from backend.app import app


class ApiFoundationTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_reports_api_and_source_separately(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response.json()["opportunity_source"], "not_connected")

    def test_jobs_endpoint_does_not_fabricate_records(self):
        response = self.client.get("/api/v1/opportunities")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "opportunity_source_not_connected")
        self.assertIn("No sample or mock jobs", response.json()["detail"]["message"])

    def test_advanced_search_contract_accepts_supported_filter_values(self):
        response = self.client.get("/api/v1/opportunities", params={
            "q": "data analysis",
            "payment_type": "hourly",
            "experience_level": "expert",
            "min_budget": 20,
            "max_budget": 80,
            "skills": "Python, SQL",
            "posted_within_days": 7,
            "project_duration": "one_to_three_months",
            "hours_per_week": "30_plus",
            "client_country": "United States",
            "client_payment_verified": "true",
            "min_client_hire_rate": 80,
            "min_client_spend": 1000,
            "max_proposals": 10,
            "contract_to_hire": "false",
            "sort_by": "client_spend",
            "page": 2,
            "page_size": 50,
        })
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "opportunity_source_not_connected")

    def test_invalid_budget_range_is_rejected(self):
        response = self.client.get(
            "/api/v1/opportunities", params={"min_budget": 500, "max_budget": 100}
        )
        self.assertEqual(response.status_code, 422)

    def test_invalid_sort_value_is_rejected(self):
        response = self.client.get("/api/v1/opportunities", params={"sort_by": "random"})
        self.assertEqual(response.status_code, 422)

    def test_invalid_experience_value_is_rejected(self):
        response = self.client.get("/api/v1/opportunities", params={"experience_level": "guru"})
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
