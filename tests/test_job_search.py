import unittest

from job_search import JobReadError, JobSearchSession, decode_mcp_response, extract_job_page


class JobSearchTests(unittest.TestCase):
    def test_decode_plain_json(self):
        self.assertEqual(decode_mcp_response('{"jobs": []}'), {"jobs": []})

    def test_decode_json_after_preface(self):
        self.assertEqual(decode_mcp_response('Upwork response:\n{"jobs": [{"id": "1"}]}'),
                         {"jobs": [{"id": "1"}]})

    def test_decode_double_escaped_mcp_text_payload(self):
        import json
        payload = {"accounts": [{"name": "Freelancer", "org_uid": "123", "role": "TALENT", "role_label": "Freelancer"}]}
        double_escaped_text = json.dumps(json.dumps(payload))[1:-1]
        envelope = json.dumps({"content": [{"type": "text", "text": double_escaped_text}], "isError": False})
        self.assertEqual(decode_mcp_response(envelope), payload)


    def test_decode_json_after_preface_with_empty_object_fragment(self):
        import json
        payload = {"content": [{"type": "text", "text": json.dumps({
            "accounts": [{"org_uid": "123", "role": "TALENT", "role_label": "Freelancer"}]
        })}], "structuredContent": None, "isError": False}
        response = 'I will call list_accounts with arguments {} and return the result.\\n' + json.dumps(payload) + '\\n[exit 0]'
        self.assertEqual(decode_mcp_response(response)["accounts"][0]["role"], "TALENT")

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
        self.assertIsNone(row["published_at"], "Database created_at is not an Upwork publication timestamp.")
        self.assertTrue(row["fetched_at"].endswith("+00:00"))

    def test_extracts_upwork_camel_case_publication_timestamps(self):
        from job_search import normalize_upwork_job
        cases = (
            ("publishedDateTime", "2026-12-15T10:00:00Z"),
            ("publishedOn", "2026-12-15T11:00:00+01:00"),
            ("createdDateTime", "2026-12-15T10:00:00Z"),
            ("published_at", "2026-12-15T10:00:00Z"),
        )
        for field, value in cases:
            with self.subTest(field=field):
                row = normalize_upwork_job({"id": field, "title": "Timestamp source", field: value})
                self.assertEqual(row["published_at"], "2026-12-15T10:00:00+00:00")

    def test_nested_marketplace_publication_timestamp_is_extracted(self):
        from job_search import normalize_upwork_job
        row = normalize_upwork_job({
            "data": {"marketplaceJobPosting": {
                "id": "nested-date", "title": "Nested timestamp",
                "publishedDateTime": "2026-12-15T10:00:00Z",
            }}
        })
        self.assertEqual(row["published_at"], "2026-12-15T10:00:00+00:00")

    def test_missing_publication_timestamp_stays_null_despite_sync_time(self):
        from job_search import normalize_upwork_job
        row = normalize_upwork_job(
            {"id": "no-published-date", "title": "No source date"},
            fetched_at="2026-12-16T09:30:00Z",
        )
        self.assertIsNone(row["published_at"])
        self.assertEqual(row["fetched_at"], "2026-12-16T09:30:00+00:00")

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


if __name__ == "__main__":
    unittest.main()
