import unittest

from job_search import JobReadError, JobSearchSession, decode_mcp_response, extract_job_page


class JobSearchTests(unittest.TestCase):
    def test_decode_plain_json(self):
        self.assertEqual(decode_mcp_response('{"jobs": []}'), {"jobs": []})

    def test_decode_json_after_preface(self):
        self.assertEqual(decode_mcp_response('Upwork response:\n{"jobs": [{"id": "1"}]}'),
                         {"jobs": [{"id": "1"}]})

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


if __name__ == "__main__":
    unittest.main()
