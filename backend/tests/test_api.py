import os
import unittest
from unittest.mock import patch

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

    def test_me_requires_bearer_token(self):
        response = self.client.get("/api/v1/me")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "missing_access_token")

    def test_me_rejects_token_when_server_auth_is_not_configured(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self.client.get("/api/v1/me", headers={"Authorization": "Bearer not-a-token"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "auth_not_configured")

    def test_me_returns_only_minimal_verified_identity(self):
        claims = {"sub": "user-123", "email": "person@example.com", "role": "authenticated", "secret": "not-returned"}
        with patch("backend.app.verify_access_token", return_value=claims):
            response = self.client.get("/api/v1/me", headers={"Authorization": "Bearer valid-test-token"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "user_id": "user-123",
            "email": "person@example.com",
            "role": "authenticated",
        })

    def test_opportunities_endpoint_still_never_fabricates_data(self):
        response = self.client.get("/api/v1/opportunities", params={"q": "Python"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["source"], "unavailable")


if __name__ == "__main__":
    unittest.main()
