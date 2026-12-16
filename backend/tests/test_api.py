import os
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import app


class ApiFoundationTests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict(os.environ, {
            "SUPABASE_URL": "https://upwork-test.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test_key",
        })
        self.env_patch.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.env_patch.stop()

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
            "q": "data analysis", "payment_type": "hourly", "experience_level": "expert",
            "min_budget": 20, "max_budget": 80, "skills": "Python, SQL",
            "posted_within_days": 7, "project_duration": "one_to_three_months",
            "hours_per_week": "30_plus", "client_country": "United States",
            "client_payment_verified": "true", "min_client_hire_rate": 80,
            "min_client_spend": 1000, "max_proposals": 10,
            "contract_to_hire": "false", "sort_by": "client_spend", "page": 2, "page_size": 50,
        })
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "opportunity_source_not_connected")

    def test_invalid_budget_range_is_rejected(self):
        response = self.client.get("/api/v1/opportunities", params={"min_budget": 500, "max_budget": 100})
        self.assertEqual(response.status_code, 422)

    def test_invalid_sort_value_is_rejected(self):
        response = self.client.get("/api/v1/opportunities", params={"sort_by": "random"})
        self.assertEqual(response.status_code, 422)

    def test_invalid_experience_value_is_rejected(self):
        response = self.client.get("/api/v1/opportunities", params={"experience_level": "guru"})
        self.assertEqual(response.status_code, 422)

    def test_me_requires_bearer_token(self):
        response = self.client.get("/api/v1/me")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "missing_access_token")

    def test_me_rejects_token_when_server_auth_is_not_configured(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self.client.get("/api/v1/me", headers={"Authorization": "Bearer not-a-token"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "auth_not_configured")

    def test_me_rejects_non_owner_when_personal_account_restriction_is_enabled(self):
        claims = {"sub": "another-user", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch.dict(os.environ, {"APP_OWNER_USER_ID": "owner-user"}):
            response = self.client.get("/api/v1/me", headers={"Authorization": "Bearer valid-test-token"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"]["code"], "personal_account_only")

    def test_me_allows_the_configured_owner(self):
        claims = {"sub": "owner-user", "email": "owner@example.com", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch.dict(os.environ, {"APP_OWNER_USER_ID": "owner-user"}):
            response = self.client.get("/api/v1/me", headers={"Authorization": "Bearer valid-test-token"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user_id"], "owner-user")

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


    def test_saved_searches_are_fetched_with_verified_user_token(self):
        claims = {"sub": "user-abc", "role": "authenticated"}
        response_body = [{"id": "search-1", "name": "Python", "filters": {"q": "Python"}}]
        mocked_response = Mock(status_code=200, content=b'[{"id":"search-1","name":"Python","filters":{"q":"Python"}}]')
        mocked_response.json.return_value = response_body
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked_response) as request:
            response = self.client.get("/api/v1/saved-searches", headers={"Authorization": "Bearer user-token"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), response_body)
        self.assertEqual(request.call_args.kwargs["headers"]["Authorization"], "Bearer user-token")
        self.assertEqual(request.call_args.kwargs["params"]["user_id"], "eq.user-abc")

    def test_create_saved_search_uses_verified_user_not_client_user_id(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        returned = [{"id": "new-id", "name": "Research", "filters": {"q": "AI"}}]
        mocked_response = Mock(status_code=201, content=b'[{"id":"new-id","name":"Research","filters":{"q":"AI"}}]')
        mocked_response.json.return_value = returned
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked_response) as request:
            response = self.client.post(
                "/api/v1/saved-searches",
                headers={"Authorization": "Bearer user-token"},
                json={"name": " Research ", "filters": {"q": "AI"}, "user_id": "attacker-user"},
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(request.call_args.kwargs["json"]["user_id"], "verified-user")
        self.assertEqual(request.call_args.kwargs["json"]["name"], "Research")

    def test_delete_saved_search_is_scoped_to_verified_user(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked_response = Mock(status_code=204, content=b"")
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked_response) as request:
            response = self.client.delete(
                "/api/v1/saved-searches/search-123",
                headers={"Authorization": "Bearer user-token"},
            )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(request.call_args.kwargs["params"]["user_id"], "eq.verified-user")
        self.assertEqual(request.call_args.kwargs["params"]["id"], "eq.search-123")

    def test_saved_search_api_requires_database_configuration(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch.dict(os.environ, {"SUPABASE_URL": "https://example.supabase.co"}, clear=True):
            response = self.client.get(
                "/api/v1/saved-searches",
                headers={"Authorization": "Bearer user-token"},
            )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "database_not_configured")

    def test_opportunities_endpoint_still_never_fabricates_data(self):
        response = self.client.get("/api/v1/opportunities", params={"q": "Python"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["source"], "unavailable")


    def test_agent_device_registration_uses_verified_user(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=201, content=b'[{"id":"device-1","device_name":"Work PC"}]')
        mocked.json.return_value = [{"id": "device-1", "device_name": "Work PC"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked) as request:
            response = self.client.post(
                "/api/v1/agent-devices",
                headers={"Authorization": "Bearer user-token"},
                json={"device_name": " Work PC ", "user_id": "attacker-user"},
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(request.call_args.kwargs["json"]["user_id"], "verified-user")
        self.assertEqual(request.call_args.kwargs["json"]["device_name"], "Work PC")

    def test_agent_job_creation_requires_owned_active_device_and_queues_read_only_search(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        device_response = Mock(status_code=200, content=b'[{"id":"device-1"}]')
        device_response.json.return_value = [{"id": "device-1"}]
        queued = [{
            "id": "job-1", "device_id": "device-1", "job_type": "upwork_job_search",
            "status": "pending",
            "request_payload": {"tool": "find_jobs", "arguments": {"action": "search", "params": {"query": "Python", "limit": 10}}},
        }]
        insert_response = Mock(status_code=201, content=b'[{"id":"job-1"}]')
        insert_response.json.return_value = queued
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", side_effect=[device_response, insert_response]) as request:
            response = self.client.post(
                "/api/v1/agent-jobs",
                headers={"Authorization": "Bearer user-token"},
                json={"device_id": "device-1", "query": " Python "},
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), queued)
        self.assertEqual(request.call_args_list[1].kwargs["json"]["user_id"], "verified-user")
        self.assertEqual(request.call_args_list[1].kwargs["json"]["request_payload"]["tool"], "find_jobs")
        self.assertEqual(request.call_args_list[1].kwargs["json"]["request_payload"]["arguments"]["action"], "search")

    def test_agent_job_creation_forwards_upwork_pagination_cursor(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        device_response = Mock(status_code=200, content=b'[{"id":"device-1"}]')
        device_response.json.return_value = [{"id": "device-1"}]
        insert_response = Mock(status_code=201, content=b'[{"id":"job-next"}]')
        insert_response.json.return_value = [{"id": "job-next"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", side_effect=[device_response, insert_response]) as request:
            response = self.client.post(
                "/api/v1/agent-jobs",
                headers={"Authorization": "Bearer user-token"},
                json={"device_id": "device-1", "query": "Python", "cursor": "next-page-token"},
            )
        self.assertEqual(response.status_code, 201)
        arguments = request.call_args_list[1].kwargs["json"]["request_payload"]["arguments"]
        self.assertEqual(arguments["action"], "search")
        self.assertEqual(arguments["params"]["cursor"], "next-page-token")
        self.assertEqual(arguments["params"]["limit"], 10)

    def test_agent_job_claim_uses_atomic_database_rpc_for_owned_device(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        device_response = Mock(status_code=200, content=b'[{"id":"device-1"}]')
        device_response.json.return_value = [{"id": "device-1"}]
        claim_response = Mock(status_code=200, content=b'[]')
        claim_response.json.return_value = []
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", side_effect=[device_response, claim_response]) as request:
            response = self.client.post(
                "/api/v1/agent-devices/device-1/jobs/next",
                headers={"Authorization": "Bearer user-token"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])
        self.assertTrue(request.call_args_list[1].args[1].endswith("/rest/v1/rpc/claim_next_agent_job"))
        self.assertEqual(request.call_args_list[1].kwargs["json"], {"p_device_id": "device-1"})

    def test_agent_job_finish_is_scoped_to_running_job_and_verified_user(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        finished = [{"id": "job-1", "status": "completed"}]
        mocked = Mock(status_code=200, content=b'[{"id":"job-1","status":"completed"}]')
        mocked.json.return_value = finished
        queued = Mock(status_code=200, content=b'[{"request_payload":{}}]')
        queued.json.return_value = [{"request_payload": {}}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", side_effect=[mocked, queued]) as request:
            response = self.client.patch(
                "/api/v1/agent-jobs/job-1",
                headers={"Authorization": "Bearer user-token"},
                json={"status": "completed", "result_payload": {"jobs": []}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"job": finished, "database_sync": {"saved_count": 0}})
        finish_call = request.call_args_list[0]
        self.assertEqual(finish_call.kwargs["params"]["user_id"], "eq.verified-user")
        self.assertEqual(finish_call.kwargs["params"]["status"], "eq.running")
        self.assertEqual(finish_call.kwargs["json"]["result_payload"], {"jobs": []})
        lookup_call = request.call_args_list[1]
        self.assertEqual(lookup_call.kwargs["params"]["user_id"], "eq.verified-user")

    def test_service_role_request_fails_clearly_when_key_is_missing(self):
        from backend.app import _supabase_service_role_request
        with patch.dict(os.environ, {"SUPABASE_URL": "https://upwork-test.supabase.co",
                                     "SUPABASE_SERVICE_ROLE_KEY": ""}):
            with self.assertRaises(HTTPException) as raised:
                _supabase_service_role_request("POST", "rpc/safe_upsert_upwork_jobs",
                                               json_body={"p_user_id": "verified-user", "p_jobs": []})
        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(raised.exception.detail["code"], "supabase_service_role_not_configured")
        self.assertIn("SUPABASE_SERVICE_ROLE_KEY", raised.exception.detail["message"])

    def test_service_role_request_sends_secret_key_only_as_apikey(self):
        from backend.app import _supabase_service_role_request
        response_mock = Mock(status_code=200, content=b"[]")
        response_mock.json.return_value = []
        with patch.dict(os.environ, {"SUPABASE_URL": "https://upwork-test.supabase.co",
                                     "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_server_only_test_key"}), \
             patch("backend.app.httpx.request", return_value=response_mock) as request:
            result = _supabase_service_role_request("POST", "rpc/safe_upsert_upwork_jobs",
                                                    json_body={"p_user_id": "verified-user", "p_jobs": []})
        self.assertEqual(result, [])
        headers = request.call_args.kwargs["headers"]
        self.assertEqual(headers["apikey"], "sb_secret_server_only_test_key")
        self.assertNotIn("Authorization", headers)

    def test_completed_agent_job_uses_service_role_rpc_with_verified_user_id(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        finished = [{"id": "job-1", "status": "completed"}]
        mocked = Mock(status_code=200, content=b'[{"id":"job-1","status":"completed"}]')
        mocked.json.return_value = finished
        normalized = [{"upwork_job_id": "upwork-123", "title": "Verified title"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app._supabase_rest_request", return_value=finished) as user_request, \
             patch("backend.app.normalize_upwork_jobs", return_value=normalized), \
             patch("backend.app._supabase_service_role_request", return_value=[{"upwork_job_id": "upwork-123"}]) as privileged:
            response = self.client.patch(
                "/api/v1/agent-jobs/job-1",
                headers={"Authorization": "Bearer user-token"},
                json={"status": "completed", "result_payload": {"jobs": [{"id": "upwork-123"}]}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["database_sync"]["saved_count"], 1)
        self.assertEqual(user_request.call_args_list[0].args[:3], ("PATCH", "agent_jobs", "user-token"))
        self.assertEqual(privileged.call_args.args[:2], ("POST", "rpc/safe_upsert_upwork_jobs"))
        self.assertEqual(privileged.call_args.kwargs["json_body"], {
            "p_user_id": "verified-user", "p_jobs": normalized
        })
        self.assertEqual(privileged.call_args.kwargs["prefer"], "return=representation")

    def test_completed_agent_job_reports_missing_service_role_key(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        finished = [{"id": "job-1", "status": "completed"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app._supabase_rest_request", return_value=finished), \
             patch("backend.app.normalize_upwork_jobs", return_value=[{"upwork_job_id": "123", "title": "Job"}]), \
             patch("backend.app._supabase_service_role_request", side_effect=HTTPException(
                 status_code=503,
                 detail={"code": "supabase_service_role_not_configured",
                         "message": "Set SUPABASE_SERVICE_ROLE_KEY in Render."},
             )) as privileged:
            response = self.client.patch(
                "/api/v1/agent-jobs/job-1",
                headers={"Authorization": "Bearer user-token"},
                json={"status": "completed", "result_payload": {"jobs": [{"id": "123"}]}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn("SUPABASE_SERVICE_ROLE_KEY", response.json()["database_sync"]["sync_warning"])
        privileged.assert_called_once()

    def test_agent_sync_requires_active_owned_device(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        device_lookup = Mock(status_code=200, content=b"[]")
        device_lookup.json.return_value = []
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=device_lookup):
            response = self.client.post(
                "/api/v1/agent-sync-runs",
                headers={"Authorization": "Bearer user-token"},
                json={"device_id": "other-users-device"},
            )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "agent_device_not_found")

    def test_agent_sync_start_creates_user_scoped_run(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        active_device = Mock(status_code=200, content=b'[{"id":"device-1"}]')
        active_device.json.return_value = [{"id": "device-1"}]
        created_run = Mock(status_code=201, content=b'[{"id":"run-1","status":"running"}]')
        created_run.json.return_value = [{"id": "run-1", "status": "running"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", side_effect=[active_device, created_run]) as request:
            response = self.client.post(
                "/api/v1/agent-sync-runs",
                headers={"Authorization": "Bearer user-token"},
                json={"device_id": "device-1"},
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(request.call_args_list[1].kwargs["json"]["user_id"], "verified-user")
        self.assertEqual(request.call_args_list[1].kwargs["json"]["status"], "running")

    def test_agent_sync_finish_only_updates_running_owned_run(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=200, content=b'[{"id":"run-1","status":"completed"}]')
        mocked.json.return_value = [{"id": "run-1", "status": "completed"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked) as request:
            response = self.client.patch(
                "/api/v1/agent-sync-runs/run-1",
                headers={"Authorization": "Bearer user-token"},
                json={"status": "completed", "records_received": 12},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(request.call_args.kwargs["params"]["user_id"], "eq.verified-user")
        self.assertEqual(request.call_args.kwargs["params"]["status"], "eq.running")
        self.assertEqual(request.call_args.kwargs["json"]["records_received"], 12)

    def test_agent_sync_finish_rejects_non_terminal_status(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims):
            response = self.client.patch(
                "/api/v1/agent-sync-runs/run-1",
                headers={"Authorization": "Bearer user-token"},
                json={"status": "running", "records_received": 0},
            )
        self.assertEqual(response.status_code, 422)


    def test_agent_heartbeat_is_scoped_to_active_owned_device(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=200, content=b'[{"id":"device-1","last_seen_at":"2026-12-14T00:00:00Z"}]')
        mocked.json.return_value = [{"id": "device-1", "last_seen_at": "2026-12-14T00:00:00Z"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked) as request:
            response = self.client.post(
                "/api/v1/agent-devices/device-1/heartbeat",
                headers={"Authorization": "Bearer user-token"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(request.call_args.args[0], "PATCH")
        self.assertEqual(request.call_args.kwargs["params"]["user_id"], "eq.verified-user")
        self.assertEqual(request.call_args.kwargs["params"]["revoked_at"], "is.null")
        self.assertIn("last_seen_at", request.call_args.kwargs["json"])


    def test_local_opportunity_import_is_user_scoped_and_never_live(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=201, content=b'[{"id":"local-1","source_type":"user_local","title":"My brief"}]')
        mocked.json.return_value = [{"id": "local-1", "source_type": "user_local", "title": "My brief"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked) as request:
            response = self.client.post(
                "/api/v1/my-opportunities/import",
                headers={"Authorization": "Bearer user-token"},
                json={"records": [{
                    "title": " My brief ",
                    "description": "Manually supplied text",
                    "original_payload": {"entered_by_user": True},
                    "user_id": "attacker-user",
                    "source_type": "upwork_live",
                }]},
            )
        self.assertEqual(response.status_code, 201)
        row = request.call_args.kwargs["json"][0]
        self.assertEqual(row["user_id"], "verified-user")
        self.assertEqual(row["source_type"], "user_local")
        self.assertEqual(row["title"], "My brief")
        self.assertNotIn("external_id", row)

    def test_local_opportunity_import_requires_at_least_one_record(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims):
            response = self.client.post(
                "/api/v1/my-opportunities/import",
                headers={"Authorization": "Bearer user-token"},
                json={"records": []},
            )
        self.assertEqual(response.status_code, 422)

    def test_user_opportunities_query_is_limited_to_local_user_records(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=200, content=b"[]")
        mocked.json.return_value = []
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked) as request:
            response = self.client.get(
                "/api/v1/my-opportunities?page=2&page_size=20",
                headers={"Authorization": "Bearer user-token"},
            )
        self.assertEqual(response.status_code, 200)
        params = request.call_args.kwargs["params"]
        self.assertEqual(params["user_id"], "eq.verified-user")
        self.assertEqual(params["source_type"], "eq.user_local")
        self.assertEqual(params["offset"], "20")


    def test_project_task_creation_checks_project_ownership(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        empty = Mock(status_code=200, content=b"[]")
        empty.json.return_value = []
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=empty):
            response = self.client.post(
                "/api/v1/projects/foreign-project/tasks",
                headers={"Authorization": "Bearer user-token"},
                json={"title": "Do work"},
            )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "project_not_found")

    def test_project_task_completion_requires_explicit_human_approval(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims):
            response = self.client.patch(
                "/api/v1/projects/project-1/tasks/task-1",
                headers={"Authorization": "Bearer user-token"},
                json={"status": "done"},
            )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "human_approval_required")

    def test_project_task_completion_accepts_explicit_approval(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=200, content=b'[{"id":"task-1","status":"done"}]')
        mocked.json.return_value = [{"id": "task-1", "status": "done"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked) as request:
            response = self.client.patch(
                "/api/v1/projects/project-1/tasks/task-1",
                headers={"Authorization": "Bearer user-token"},
                json={"approved": True},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(request.call_args.kwargs["json"]["status"], "done")
        self.assertIn("approved_at", request.call_args.kwargs["json"])

    def test_proposal_cannot_be_marked_submitted_via_api(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims):
            response = self.client.patch(
                "/api/v1/proposals/proposal-1",
                headers={"Authorization": "Bearer user-token"},
                json={"status": "submitted"},
            )
        self.assertEqual(response.status_code, 422)

    def test_new_proposal_is_always_created_as_draft(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=201, content=b'[{"id":"p-1","status":"draft"}]')
        mocked.json.return_value = [{"id": "p-1", "status": "draft"}]
        with patch("backend.app.verify_access_token", return_value=claims), \
             patch("backend.app.httpx.request", return_value=mocked) as request:
            response = self.client.post(
                "/api/v1/proposals",
                headers={"Authorization": "Bearer user-token"},
                json={"title": "Job proposal", "status": "approved", "user_id": "attacker"},
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(request.call_args.kwargs["json"]["status"], "draft")
        self.assertEqual(request.call_args.kwargs["json"]["user_id"], "verified-user")


    def test_ai_analysis_requires_provider_configuration(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        from fastapi import HTTPException
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app._verified_upwork_job", return_value={
                "upwork_job_id": "job-1", "title": "Research",
                "description_clean": "Analyze public data", "description_status": "full"
            }):
              with patch("backend.app._verified_profile_facts", return_value="لا يوجد ملف مهني محفوظ لهذا المستخدم حتى الآن."):
                with patch("backend.app.generate_text", side_effect=HTTPException(
                    status_code=503,
                    detail={"code": "ai_provider_not_configured", "message": "not configured"},
                )):
                    response = self.client.post(
                        "/api/v1/ai/analyze-opportunity",
                        headers={"Authorization": "Bearer user-token"},
                        json={"upwork_job_id": "job-1"},
                    )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "ai_provider_not_configured")

    def test_ai_proposal_draft_uses_authenticated_profile_and_returns_separate_languages(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        profile_facts = "المهارات: Python\nالخبرة العملية المدخلة: 4 years"
        generated = '{"draft_en":"English proposal","draft_ar":"مسودة عربية"}'
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app._verified_upwork_job", return_value={
                "upwork_job_id": "job-1", "title": "Python task",
                "description_clean": "Build a script from saved source", "description_status": "full"
            }):
              with patch("backend.app._verified_profile_facts", return_value=profile_facts):
                with patch("backend.app.generate_text", return_value=generated) as generate:
                    response = self.client.post(
                        "/api/v1/ai/draft-proposal",
                        headers={"Authorization": "Bearer user-token"},
                        json={"upwork_job_id": "job-1", "title": "Attacker title",
                              "description": "Attacker snippet",
                              "additional_direction": "Focus on data quality."},
                    )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["submitted"], "false")
        self.assertEqual(response.json()["draft_en"], "English proposal")
        self.assertEqual(response.json()["draft_ar"], "مسودة عربية")
        self.assertIn(profile_facts, generate.call_args.kwargs["user_input"])
        self.assertIn("Build a script from saved source", generate.call_args.kwargs["user_input"])
        self.assertIn("Focus on data quality.", generate.call_args.kwargs["user_input"])
        self.assertNotIn("Attacker snippet", generate.call_args.kwargs["user_input"])
        self.assertNotIn("Attacker title", generate.call_args.kwargs["user_input"])

    def test_ai_proposal_requires_saved_professional_profile(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app._verified_upwork_job", return_value={
                "upwork_job_id": "job-1", "title": "Python task",
                "description_clean": "Saved full description", "description_status": "full"
            }):
              with patch("backend.app._verified_profile_facts", return_value="ملف المستخدم موجود لكنه لا يحتوي حقائق مهنية مدخلة."):
                response = self.client.post(
                    "/api/v1/ai/draft-proposal",
                    headers={"Authorization": "Bearer user-token"},
                    json={"upwork_job_id": "job-1"},
                )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "professional_profile_incomplete")

    def test_ai_opportunity_analysis_uses_authenticated_profile_facts(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        profile_facts = "المهارات: تحليل البيانات وPython"
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app._verified_upwork_job", return_value={
                "upwork_job_id": "job-1", "title": "Data analyst",
                "description_clean": "Saved authoritative job description", "description_status": "full"
            }):
              with patch("backend.app._verified_profile_facts", return_value=profile_facts):
                with patch("backend.app.generate_text", return_value="تحليل الوظيفة") as generate:
                    response = self.client.post(
                        "/api/v1/ai/analyze-opportunity",
                        headers={"Authorization": "Bearer user-token"},
                        json={
                            "upwork_job_id": "job-1",
                            "title": "Attacker supplied title",
                            "description": "Attacker supplied incomplete snippet",
                            "user_supplied_profile_facts": "untrusted browser facts",
                        },
                    )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["analysis_ar"], "تحليل الوظيفة")
        self.assertIn(profile_facts, generate.call_args.kwargs["user_input"])
        self.assertNotIn("untrusted browser facts", generate.call_args.kwargs["user_input"])
        self.assertIn("Saved authoritative job description", generate.call_args.kwargs["user_input"])
        self.assertNotIn("Attacker supplied incomplete snippet", generate.call_args.kwargs["user_input"])
        self.assertNotIn("Attacker supplied title", generate.call_args.kwargs["user_input"])

    def test_ai_endpoints_never_send_incomplete_or_missing_descriptions_to_gemini(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        for path in ("/api/v1/ai/analyze-opportunity", "/api/v1/ai/draft-proposal"):
            for saved_row in (
                {"upwork_job_id": "job-1", "title": "Partial", "description_clean": "preview", "description_status": "incomplete"},
                {"upwork_job_id": "job-1", "title": "Missing", "description_clean": "", "description_status": "full"},
            ):
                with self.subTest(path=path, saved_row=saved_row), \
                     patch("backend.app.verify_access_token", return_value=claims), \
                     patch("backend.app._supabase_rest_request", return_value=[saved_row]) as database, \
                     patch("backend.app.generate_text") as generate:
                    response = self.client.post(
                        path,
                        headers={"Authorization": "Bearer user-token"},
                        json={"upwork_job_id": "job-1", "title": "untrusted", "description": "untrusted snippet"},
                    )
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.json()["detail"]["code"], "full_job_description_required")
                generate.assert_not_called()
                self.assertEqual(database.call_args.kwargs["params"]["user_id"], "eq.verified-user")

    def test_ai_job_lookup_is_scoped_to_authenticated_user_and_uses_saved_full_text(self):
        from backend.app import _verified_upwork_job
        claims = {"sub": "verified-user", "role": "authenticated"}
        saved = [{"upwork_job_id": "job-1", "title": "Database title",
                  "description_clean": "Database full description", "description_status": "full"}]
        with patch("backend.app._supabase_rest_request", return_value=saved) as database:
            job = _verified_upwork_job("user-token", claims, "job-1")
        self.assertEqual(job["description_clean"], "Database full description")
        self.assertEqual(database.call_args.args[:3], ("GET", "upwork_jobs", "user-token"))
        self.assertEqual(database.call_args.kwargs["params"]["user_id"], "eq.verified-user")
        self.assertEqual(database.call_args.kwargs["params"]["upwork_job_id"], "eq.job-1")

    def test_ai_analysis_requires_authentication(self):
        response = self.client.post(
            "/api/v1/ai/analyze-opportunity",
            json={"upwork_job_id": "job-1"},
        )
        self.assertEqual(response.status_code, 401)


    def test_profile_update_uses_authenticated_user_id(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=200, content=b'[{"id":"verified-user","experience_level":"expert"}]')
        mocked.json.return_value = [{"id": "verified-user", "experience_level": "expert"}]
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app.httpx.request", return_value=mocked) as request:
                    response = self.client.patch(
                        "/api/v1/profile",
                        headers={"Authorization": "Bearer user-token"},
                        json={"experience_level": "expert", "id": "attacker-user"},
                    )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(request.call_args.kwargs["params"]["id"], "eq.verified-user")
            self.assertNotIn("id", request.call_args.kwargs["json"])

    def test_profile_rejects_unknown_experience_level(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims):
            response = self.client.patch(
                "/api/v1/profile",
                headers={"Authorization": "Bearer user-token"},
                json={"experience_level": "guru"},
            )
        self.assertEqual(response.status_code, 422)


    def test_client_message_creation_checks_client_ownership(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        empty = Mock(status_code=200, content=b"[]")
        empty.json.return_value = []
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app.httpx.request", return_value=empty):
                response = self.client.post(
                    "/api/v1/clients/other-user-client/messages",
                    headers={"Authorization": "Bearer user-token"},
                    json={"direction": "inbound", "body_original": "Hello"},
                )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "client_not_found")

    def test_client_creation_uses_verified_user(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=201, content=b'[{"id":"client-1","display_name":"Client"}]')
        mocked.json.return_value = [{"id": "client-1", "display_name": "Client"}]
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app.httpx.request", return_value=mocked) as request:
                response = self.client.post(
                    "/api/v1/clients",
                    headers={"Authorization": "Bearer user-token"},
                    json={"display_name": "Client", "user_id": "attacker"},
                )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(request.call_args.kwargs["json"]["user_id"], "verified-user")

    def test_ai_client_message_suggestion_is_never_sent(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app.generate_text", return_value="Summary and suggested reply"):
                response = self.client.post(
                    "/api/v1/ai/analyze-client-message",
                    headers={"Authorization": "Bearer user-token"},
                    json={"body_original": "Can you deliver next week?"},
                )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sent"], "false")
        self.assertEqual(response.json()["analysis_and_reply"], "Summary and suggested reply")


    def test_explicit_job_details_request_queues_find_jobs_get(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        device_response = Mock(status_code=200, content=b'[{"id":"device-1"}]')
        device_response.json.return_value = [{"id": "device-1"}]
        saved_response = Mock(status_code=200, content=b'[]')
        saved_response.json.return_value = []
        queued_response = Mock(status_code=201, content=b'[{"id":"queued-1"}]')
        queued_response.json.return_value = [{"id": "queued-1"}]
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app.httpx.request", side_effect=[device_response, saved_response, queued_response]) as request:
                response = self.client.post(
                    "/api/v1/agent-jobs/details",
                    headers={"Authorization": "Bearer user-token"},
                    json={"device_id": "device-1", "job_id": "123456"},
                )
        self.assertEqual(response.status_code, 201)
        payload = request.call_args_list[2].kwargs["json"]["request_payload"]
        self.assertEqual(payload["tool"], "find_jobs")
        self.assertEqual(payload["arguments"]["action"], "get")
        self.assertEqual(payload["arguments"]["params"]["id"], "123456")

    def test_explicit_job_details_request_skips_when_full_description_is_saved(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        device_response = Mock(status_code=200, content=b'[{"id":"device-1"}]')
        device_response.json.return_value = [{"id": "device-1"}]
        saved_response = Mock(status_code=200, content=b'[{"description_clean":"Full text","description_status":"full"}]')
        saved_response.json.return_value = [{"description_clean": "Full text", "description_status": "full"}]
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app.httpx.request", side_effect=[device_response, saved_response]) as request:
                response = self.client.post(
                    "/api/v1/agent-jobs/details",
                    headers={"Authorization": "Bearer user-token"},
                    json={"device_id": "device-1", "job_id": "123456"},
                )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "job_description_already_saved")
        self.assertEqual(request.call_count, 2)

    def test_upwork_jobs_are_read_from_user_scoped_database_filters(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        rows = [{"upwork_job_id": "job-1", "user_status": "new"}]
        mocked = Mock(status_code=200, content=b'[{"upwork_job_id":"job-1","user_status":"new"}]')
        mocked.json.return_value = rows
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app.httpx.request", return_value=mocked) as request:
                response = self.client.get(
                    "/api/v1/upwork-jobs",
                    headers={"Authorization": "Bearer user-token"},
                    params={"published_within_hours": 24, "proposals_max": 9,
                            "client_verified": "true", "min_client_rating": 4.5, "sort_by": "score"},
                )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(request.call_args.kwargs["params"]["user_id"], "eq.verified-user")
        self.assertEqual(request.call_args.kwargs["params"]["proposals_max"], "lte.9")
        self.assertEqual(request.call_args.kwargs["params"]["client_verified"], "eq.true")
        self.assertEqual(request.call_args.kwargs["params"]["client_rating"], "gte.4.5")
        self.assertEqual(request.call_args.kwargs["params"]["order"], "opportunity_score.desc.nullslast")

    def test_upwork_job_lookup_can_target_exact_ids_without_upwork_calls(self):
        claims = {"sub": "verified-user", "role": "authenticated"}
        mocked = Mock(status_code=200, content=b'[]')
        mocked.json.return_value = []
        with patch("backend.app.verify_access_token", return_value=claims):
            with patch("backend.app.httpx.request", return_value=mocked) as request:
                response = self.client.get(
                    "/api/v1/upwork-jobs",
                    headers={"Authorization": "Bearer user-token"},
                    params={"upwork_job_ids": "123,~02abc", "include_ignored": "true"},
                )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(request.call_args.kwargs["params"]["upwork_job_id"], "in.(123,~02abc)")



if __name__ == "__main__":
    unittest.main()


class ApiCrudOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict(os.environ, {"SUPABASE_URL":"https://upwork-test.supabase.co","SUPABASE_PUBLISHABLE_KEY":"sb_publishable_test_key"})
        self.env_patch.start()
        self.client = TestClient(app)
    def tearDown(self): self.env_patch.stop()
    def _mock(self, rows):
        import json
        response=Mock(status_code=200,content=json.dumps(rows).encode()); response.json.return_value=rows; return response
    def test_patch_local_opportunity_uses_verified_subject_and_local_source(self):
        with patch("backend.app.verify_access_token",return_value={"sub":"verified-user","role":"authenticated"}),patch("backend.app.httpx.request",return_value=self._mock([{"id":"local-1"}])) as request:
            response=self.client.patch("/api/v1/my-opportunities/local-1",headers={"Authorization":"Bearer token"},json={"title":"Updated","user_id":"attacker"})
        self.assertEqual(response.status_code,200); self.assertEqual(request.call_args.kwargs["params"]["user_id"],"eq.verified-user"); self.assertEqual(request.call_args.kwargs["params"]["source_type"],"eq.user_local")
    def test_delete_local_opportunity_returns_404_for_foreign_row(self):
        with patch("backend.app.verify_access_token",return_value={"sub":"verified-user","role":"authenticated"}),patch("backend.app.httpx.request",return_value=self._mock([])) as request:
            response=self.client.delete("/api/v1/my-opportunities/foreign",headers={"Authorization":"Bearer token"})
        self.assertEqual(response.status_code,404); self.assertEqual(request.call_args.kwargs["params"]["user_id"],"eq.verified-user")
    def test_delete_proposal_protects_submitted_and_scopes_owner(self):
        with patch("backend.app.verify_access_token",return_value={"sub":"verified-user","role":"authenticated"}),patch("backend.app.httpx.request",return_value=self._mock([])) as request:
            response=self.client.delete("/api/v1/proposals/foreign",headers={"Authorization":"Bearer token"})
        self.assertEqual(response.status_code,404); self.assertEqual(request.call_args.kwargs["params"]["status"],"not.eq.submitted"); self.assertEqual(request.call_args.kwargs["params"]["user_id"],"eq.verified-user")
    def test_delete_task_scopes_owner_project_and_task(self):
        with patch("backend.app.verify_access_token",return_value={"sub":"verified-user","role":"authenticated"}),patch("backend.app.httpx.request",return_value=self._mock([])) as request:
            response=self.client.delete("/api/v1/projects/p1/tasks/t1",headers={"Authorization":"Bearer token"})
        self.assertEqual(response.status_code,404); p=request.call_args.kwargs["params"]; self.assertEqual(p["user_id"],"eq.verified-user"); self.assertEqual(p["project_id"],"eq.p1"); self.assertEqual(p["id"],"eq.t1")


class ExtendedCrudOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict(os.environ, {
            "SUPABASE_URL": "https://upwork-test.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test_key",
        })
        self.env_patch.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.env_patch.stop()

    def _mock(self, rows):
        import json
        response = Mock(status_code=200, content=json.dumps(rows).encode())
        response.json.return_value = rows
        return response

    def _auth(self):
        return patch("backend.app.verify_access_token", return_value={"sub": "verified-user", "role": "authenticated"})

    def test_patch_saved_search_scopes_verified_user(self):
        with self._auth(), patch("backend.app.httpx.request", return_value=self._mock([{"id":"s1"}])) as request:
            response = self.client.patch("/api/v1/saved-searches/s1", headers={"Authorization":"Bearer token"},
                json={"name":"Updated","filters":{"q":"python"},"user_id":"attacker"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(request.call_args.kwargs["params"]["user_id"], "eq.verified-user")
        self.assertEqual(request.call_args.kwargs["json"], {"name":"Updated","filters":{"q":"python"}})

    def test_patch_client_scopes_verified_user(self):
        with self._auth(), patch("backend.app.httpx.request", return_value=self._mock([{"id":"c1"}])) as request:
            response = self.client.patch("/api/v1/clients/c1", headers={"Authorization":"Bearer token"},
                json={"display_name":"Updated","user_id":"attacker"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(request.call_args.kwargs["params"]["user_id"], "eq.verified-user")
        self.assertNotIn("user_id", request.call_args.kwargs["json"])

    def test_delete_client_scopes_verified_user_and_returns_404_for_foreign(self):
        with self._auth(), patch("backend.app.httpx.request", return_value=self._mock([])) as request:
            response = self.client.delete("/api/v1/clients/c2", headers={"Authorization":"Bearer token"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(request.call_args.kwargs["params"]["user_id"], "eq.verified-user")

    def test_patch_client_message_checks_client_and_message_ownership(self):
        owned = self._mock([{"id":"c1"}])
        updated = self._mock([{"id":"m1","body_original":"Edited"}])
        with self._auth(), patch("backend.app.httpx.request", side_effect=[owned, updated]) as request:
            response = self.client.patch("/api/v1/clients/c1/messages/m1",
                headers={"Authorization":"Bearer token"}, json={"body_original":"Edited","user_id":"attacker"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(request.call_args_list[0].kwargs["params"]["user_id"], "eq.verified-user")
        params = request.call_args_list[1].kwargs["params"]
        self.assertEqual(params["user_id"], "eq.verified-user")
        self.assertEqual(params["client_id"], "eq.c1")
        self.assertEqual(params["id"], "eq.m1")
        self.assertNotIn("user_id", request.call_args_list[1].kwargs["json"])

    def test_delete_client_message_scopes_client_message_and_owner(self):
        owned = self._mock([{"id":"c1"}])
        deleted = self._mock([{"id":"m1"}])
        with self._auth(), patch("backend.app.httpx.request", side_effect=[owned, deleted]) as request:
            response = self.client.delete("/api/v1/clients/c1/messages/m1", headers={"Authorization":"Bearer token"})
        self.assertEqual(response.status_code, 204)
        params = request.call_args_list[1].kwargs["params"]
        self.assertEqual(params["user_id"], "eq.verified-user")
        self.assertEqual(params["client_id"], "eq.c1")
        self.assertEqual(params["id"], "eq.m1")
