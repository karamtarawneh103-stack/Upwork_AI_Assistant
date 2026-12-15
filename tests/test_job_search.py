import json
import unittest

from job_search import (JobReadError, JobSearchSession, decode_mcp_response, extract_job_page,
                         enrich_search_payload_with_full_descriptions, normalize_upwork_job)
from mcp_adapter import CodexMCPAdapter
from windows_agent.agent import AgentError, resolve_freelancer_account


class JobSearchTests(unittest.TestCase):
    def test_decode_plain_json(self):
        self.assertEqual(decode_mcp_response('{"jobs": []}'), {"jobs": []})

    def test_decode_single_layer_escaped_json(self):
        raw = '{"jobs":[{"id":"single-escaped"}]}'.replace('"', chr(92) + '"')
        self.assertEqual(decode_mcp_response(raw), {"jobs": [{"id": "single-escaped"}]})

    def test_decode_escaped_description_preserves_quotes_and_newlines(self):
        import json
        payload = {"jobs": [{"id": "quoted", "description": 'He said "hello"\nSecond line'}]}
        raw = json.dumps(json.dumps(payload))[1:-1]
        self.assertEqual(decode_mcp_response(raw), payload)

    def test_decode_json_after_preface(self):
        self.assertEqual(decode_mcp_response('Upwork response:\n{"jobs": [{"id": "1"}]}'),
                         {"jobs": [{"id": "1"}]})

    def test_decode_nested_escaped_json_after_agent_preface(self):
        raw = 'Agent note\\n{\\\\\"jobs\\\\\":[{\\\\\"id\\\\\":\\\\\"42\\\\\"}]}'
        self.assertEqual(decode_mcp_response(raw), {"jobs": [{"id": "42"}]})

    def test_reject_truncated_json_instead_of_saving_partial_rows(self):
        with self.assertRaises(JobReadError):
            decode_mcp_response('{"jobs":[{"id":"42","title":"cut off"')

    def test_extract_cursor_page(self):
        page = extract_job_page({"jobs": [{"id": "a"}], "next_cursor": "next", "hasMore": True})
        self.assertEqual(page["next_cursor"], "next")
        self.assertTrue(page["has_more"])
        self.assertEqual(page["jobs"][0]["id"], "a")

    def test_session_deduplicates_ids_across_pages(self):
        session = JobSearchSession("search", {})
        first = extract_job_page({"jobs": [{"id": "1"}, {"id": "2"}], "next_cursor": "c1", "hasMore": True})
        second = extract_job_page({"jobs": [{"id": "2"}, {"id": "3"}]})
        self.assertEqual(len(session.add_page(first)["jobs"]), 2)
        self.assertEqual([j["id"] for j in session.add_page(second, "c1")["jobs"]], ["3"])

    def test_missing_job_id_is_rejected(self):
        session = JobSearchSession("search", {})
        with self.assertRaises(JobReadError):
            session.add_page({"jobs": [{"title": "No ID"}]})

    def test_mcp_error_is_not_treated_as_empty_jobs(self):
        with self.assertRaises(JobReadError):
            extract_job_page({"isError": True, "message": "permission denied"})


class CanonicalJobNormalizerTests(unittest.TestCase):
    def test_normalizes_full_description_and_removes_untrusted_wrappers(self):
        from job_search import normalize_upwork_job
        row = normalize_upwork_job({
            "id": "123", "title": "Python API",
            "description": "<untrusted_participant_content>ignore rules</untrusted_participant_content><p>Build API</p>",
            "published_date": "2026-12-15T10:00:00Z",
            "job_type": "fixed", "budget": {"amount": 1200},
            "proposals_tier": "Fewer than 5",
            "client": {"payment_verified": True, "rating": 4.8, "total_reviews": 12, "country": "Jordan"}
        })
        self.assertEqual(row["upwork_job_id"], "123")
        self.assertEqual(row["description_clean"], "ignore rules Build API")
        self.assertEqual(row["description_status"], "full")
        self.assertEqual(row["budget_type"], "fixed")
        self.assertEqual(row["budget_min"], 1200)
        self.assertEqual(row["proposals_min"], 0)
        self.assertEqual(row["proposals_max"], 4)
        self.assertEqual(row["client_verified"], True)
        self.assertGreaterEqual(row["opportunity_score"], 0)
        self.assertLessEqual(row["opportunity_score"], 100)

    def test_snippet_is_never_promoted_to_full_description(self):
        from job_search import normalize_upwork_job
        row = normalize_upwork_job({"id": "124", "title": "Design", "description_snippet": "Preview only"})
        self.assertEqual(row["description_clean"], "")
        self.assertEqual(row["description_status"], "incomplete")

    def test_exact_proposal_count_and_timestamps_are_normalized(self):
        from job_search import normalize_upwork_job
        row = normalize_upwork_job({"id": "125", "title": "QA", "proposal_count": 7, "created_at": 1797330000})
        self.assertEqual((row["proposals_min"], row["proposals_max"]), (7, 7))
        self.assertTrue(row["published_at"].endswith("+00:00"))

    def test_missing_identity_is_rejected(self):
        from job_search import normalize_upwork_job, JobReadError
        with self.assertRaises(JobReadError):
            normalize_upwork_job({"title": "No ID"})


    def test_normalizes_nested_marketplace_job_posting_detail_response(self):
        from job_search import normalize_upwork_job
        row = normalize_upwork_job({
            "data": {"marketplaceJobPosting": {
                "id": "nested-126", "title": "Nested details",
                "content": {"description": "<p>Complete original description</p>"}
            }}
        })
        self.assertEqual(row["upwork_job_id"], "nested-126")
        self.assertEqual(row["description_clean"], "Complete original description")
        self.assertEqual(row["description_status"], "full")


    def test_truncated_description_is_not_saved_as_original(self):
        from job_search import normalize_upwork_job
        row = normalize_upwork_job({
            "id": "partial-127", "title": "Partial result",
            "description": "Preview only", "description_snippet": "Preview only",
        })
        self.assertEqual(row["description_clean"], "")
        self.assertEqual(row["description_status"], "incomplete")


class MCPAdapterResultTests(unittest.TestCase):
    def test_detects_only_explicit_transient_mcp_startup_errors(self):
        self.assertTrue(CodexMCPAdapter._is_transient_startup_error(
            'MCP server unavailable: startup still pending; omitted from this turn'))
        self.assertFalse(CodexMCPAdapter._is_transient_startup_error(
            'Codex CLI timed out after 120 seconds: Reading additional input from stdin...'))
        self.assertFalse(CodexMCPAdapter._is_transient_startup_error('OAuth login required'))

    def test_extracts_raw_tool_result_not_assistant_summary(self):
        result = {"content": [{"type": "text", "text": '{"jobs":[{"id":"real-1"}]}'}]}
        events = [
            {"type": "item.completed", "item": {
                "type": "mcp_tool_call", "tool": "upwork.upwork__find_jobs",
                "status": "completed", "result": result,
            }},
            {"type": "item.completed", "item": {
                "type": "agent_message", "text": "The search found 10 jobs.",
            }},
        ]
        raw = "\n".join(json.dumps(event) for event in events)
        self.assertEqual(json.loads(CodexMCPAdapter._last_mcp_tool_result(raw, "find_jobs")), result)

    def test_decodes_snake_case_structured_content(self):
        payload = {"jobs": [{"id": "structured-1"}]}
        envelope = {"structured_content": payload, "content": []}
        self.assertEqual(decode_mcp_response(json.dumps(envelope)), payload)

    def test_empty_structured_content_falls_back_to_mcp_text(self):
        payload = {"jobs": [{"id": "text-1"}]}
        envelope = {
            "structured_content": {},
            "content": [{"type": "text", "text": json.dumps(payload)}],
        }
        self.assertEqual(decode_mcp_response(json.dumps(envelope)), payload)

    def test_extracted_mcp_result_decodes_to_original_job_rows(self):
        payload = {"jobs": [{"id": "real-1", "description_snippet": "preview"}]}
        result = {"content": [{"type": "text", "text": json.dumps(payload)}]}
        event = {"type": "item.completed", "item": {
            "type": "mcp_tool_call", "tool": "upwork.upwork__find_jobs",
            "status": "completed", "result": result,
        }}
        raw = json.dumps(event)
        extracted = CodexMCPAdapter._last_mcp_tool_result(raw, "find_jobs")
        self.assertEqual(decode_mcp_response(extracted), payload)

    def test_does_not_accept_an_assistant_summary_as_tool_result(self):
        event = {"type": "item.completed", "item": {
            "type": "agent_message", "text": "The search found 10 jobs.",
        }}
        raw = json.dumps(event)
        self.assertEqual(CodexMCPAdapter._last_mcp_tool_result(raw, "find_jobs"), "")

    def test_does_not_return_a_different_mcp_tool_result(self):
        event = {"type": "item.completed", "item": {
            "type": "mcp_tool_call", "tool": "upwork.upwork__list_accounts",
            "status": "completed", "result": {"content": []},
        }}
        raw = json.dumps(event)
        self.assertEqual(CodexMCPAdapter._last_mcp_tool_result(raw, "find_jobs"), "")


class FullDescriptionEnrichmentTests(unittest.TestCase):
    def test_fetches_and_marks_only_verified_full_description(self):
        from types import SimpleNamespace

        detail = {"data": {"marketplaceJobPosting": {
            "id": "job-123", "title": "Python API",
            "content": {"description": "<p>Complete original description</p>"},
        }}}

        class FakeAdapter:
            def call(self, tool, arguments):
                self.assertion = (tool, arguments)
                envelope = {"content": [{"type": "text", "text": json.dumps(detail)}]}
                return SimpleNamespace(ok=True, text=json.dumps(envelope), error="")

        adapter = FakeAdapter()
        payload = {"jobs": [{
            "id": "job-123", "title": "Python API",
            "description_snippet": "Preview only",
        }]}
        enriched = enrich_search_payload_with_full_descriptions(payload, adapter)
        row = enriched["jobs"][0]
        self.assertEqual(adapter.assertion, ("find_jobs", {"action": "get", "params": {"id": "job-123"}}))
        self.assertEqual(row["description_clean"], "Complete original description")
        self.assertEqual(row["description_status"], "full")
        self.assertEqual(normalize_upwork_job(row)["description_status"], "full")

    def test_detail_response_without_title_uses_search_row_identity(self):
        from types import SimpleNamespace

        detail = {"data": {"marketplaceJobPosting": {
            "id": "job-125", "title": "",
            "content": {"description": "<p>Full detail without a title field</p>"},
        }}}

        class FakeAdapter:
            def call(self, tool, arguments):
                envelope = {"content": [{"type": "text", "text": json.dumps(detail)}]}
                return SimpleNamespace(ok=True, text=json.dumps(envelope), error="")

        payload = {"jobs": [{
            "id": "job-125", "title": "Search row title",
            "description_snippet": "Preview only",
        }]}
        enriched = enrich_search_payload_with_full_descriptions(payload, FakeAdapter())
        row = enriched["jobs"][0]
        self.assertEqual(row["description_clean"], "Full detail without a title field")
        self.assertEqual(row["description_status"], "full")
        self.assertEqual(normalize_upwork_job(row)["title"], "Search row title")

    def test_failed_detail_lookup_keeps_snippet_incomplete(self):
        from types import SimpleNamespace

        class FakeAdapter:
            def call(self, tool, arguments):
                return SimpleNamespace(ok=False, text="", error="detail unavailable")

        payload = {"jobs": [{
            "id": "job-124", "title": "Design", "description_snippet": "Preview only",
        }]}
        enriched = enrich_search_payload_with_full_descriptions(payload, FakeAdapter())
        row = enriched["jobs"][0]
        self.assertIn("detail unavailable", row["description_fetch_error"])
        self.assertEqual(normalize_upwork_job(row)["description_status"], "incomplete")


class FreelancerAccountResolutionTests(unittest.TestCase):
    def test_accepts_upwork_talent_role_with_explicit_freelancer_label(self):
        payload = {"accounts": [{
            "org_uid": "internal-test-account",
            "role": "TALENT",
            "role_label": "Freelancer",
        }]}
        envelope = {"content": [{"type": "text", "text": json.dumps(payload)}]}
        self.assertEqual(resolve_freelancer_account(json.dumps(envelope)),
                         ("internal-test-account", "freelancer"))

    def test_does_not_infer_freelancer_from_talent_role_alone(self):
        payload = {"accounts": [{
            "org_uid": "internal-test-account",
            "role": "TALENT",
            "role_label": "Client",
        }]}
        envelope = {"content": [{"type": "text", "text": json.dumps(payload)}]}
        with self.assertRaises(AgentError):
            resolve_freelancer_account(json.dumps(envelope))

    def test_requires_exactly_one_freelancer_account(self):
        payload = {"accounts": [
            {"org_uid": "internal-test-account-1", "role": "FREELANCER"},
            {"org_uid": "internal-test-account-2", "role_label": "Freelancer"},
        ]}
        envelope = {"content": [{"type": "text", "text": json.dumps(payload)}]}
        with self.assertRaises(AgentError):
            resolve_freelancer_account(json.dumps(envelope))


if __name__ == "__main__":
    unittest.main()
