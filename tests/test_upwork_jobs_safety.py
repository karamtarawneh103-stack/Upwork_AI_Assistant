import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "supabase" / "migrations" / "20261215120000_create_safe_upwork_jobs.sql"
PUBLISHED_AT_MIGRATION = ROOT / "supabase" / "migrations" / "20261216121500_refresh_upwork_published_at.sql"


class UpworkJobsProtectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = MIGRATION.read_text(encoding="utf-8").lower()
        cls.published_at_sql = PUBLISHED_AT_MIGRATION.read_text(encoding="utf-8").lower()

    def test_migration_never_drops_existing_tables(self):
        self.assertNotIn("drop table", self.sql)
        self.assertIn("create table if not exists public.upwork_jobs", self.sql)

    def test_upsert_only_updates_sync_fields_and_description_recovery(self):
        start = self.sql.index("on conflict (user_id, upwork_job_id) do update")
        end = self.sql.index("returning public.upwork_jobs.*", start)
        update_clause = self.sql[start:end]
        for field in ("proposals_min", "proposals_max", "proposals_label", "last_synced_at"):
            self.assertIn(field + " = excluded." + field, update_clause)
        for field in ("user_status", "notes", "ai_analysis", "ai_score", "proposal_drafts", "is_archived"):
            self.assertNotIn(field + " =", update_clause)
        self.assertIn("description_clean = case", update_clause)
        self.assertIn("description_status = case", update_clause)
        self.assertIn("description_status = 'incomplete'", update_clause)

    def test_publication_timestamp_refresh_uses_source_payload_and_never_sync_time(self):
        self.assertIn("source_payload->>'publisheddatetime'", self.published_at_sql)
        self.assertIn("source_payload #>> '{data,marketplacejobposting,publisheddatetime}'", self.published_at_sql)
        self.assertIn("set published_at = case", self.published_at_sql)
        self.assertIn("else null", self.published_at_sql)
        self.assertIn("published_at = coalesce(excluded.published_at, public.upwork_jobs.published_at)", self.published_at_sql)
        self.assertNotIn("created_at", self.published_at_sql)
        self.assertNotIn("last_synced_at = excluded.published_at", self.published_at_sql)

    def test_table_is_user_isolated_with_rls(self):
        self.assertIn("alter table public.upwork_jobs enable row level security", self.sql)
        self.assertIn("user_id = (select auth.uid())", self.sql)
        self.assertIn("upwork_jobs_select_own", self.sql)
        self.assertNotIn("create policy upwork_jobs_insert_own", self.sql)
        self.assertIn("drop policy if exists upwork_jobs_insert_own", self.sql)
        self.assertIn("upwork_jobs_update_own", self.sql)

    def test_authenticated_clients_can_update_only_the_six_user_owned_columns(self):
        self.assertIn("revoke insert, update on table public.upwork_jobs from public, anon, authenticated", self.sql)
        self.assertIn("grant select on public.upwork_jobs to authenticated", self.sql)
        grant = self.sql.split("grant update (", 1)[1].split(") on public.upwork_jobs", 1)[0]
        for column in ("user_status", "notes", "ai_analysis", "ai_score", "proposal_drafts", "is_archived"):
            self.assertIn(column, grant)
        self.assertNotIn("grant select, insert, update on public.upwork_jobs", self.sql)
        revoked = self.sql.split("revoke update (", 1)[1].split(") on public.upwork_jobs", 1)[0]
        for column in ("upwork_job_id", "title", "description_clean", "description_status", "source_payload"):
            self.assertIn(column, revoked)

    def test_sync_rpc_is_privileged_but_authentication_and_payload_validation_remain(self):
        self.assertIn("security definer", self.sql)
        self.assertIn("set search_path = public", self.sql)
        self.assertIn("if coalesce(auth.role(), '') <> 'service_role'", self.sql)
        self.assertIn("if p_user_id is null", self.sql)
        self.assertIn("drop function if exists public.safe_upsert_upwork_jobs(jsonb)", self.sql)
        self.assertIn("drop function if exists public.safe_upsert_upwork_jobs(uuid, jsonb)", self.sql)
        self.assertIn("create function public.safe_upsert_upwork_jobs(p_user_id uuid, p_jobs jsonb)", self.sql)
        self.assertIn("revoke all privileges on function public.safe_upsert_upwork_jobs(uuid, jsonb) from public, anon, authenticated", self.sql)
        self.assertIn("grant execute on function public.safe_upsert_upwork_jobs(uuid, jsonb) to service_role", self.sql)
        self.assertIn("p_user_id, upwork_job_id", self.sql)
        self.assertNotIn("grant execute on function public.safe_upsert_upwork_jobs(jsonb) to authenticated", self.sql)
        self.assertIn("a full description must contain non-empty description_clean", self.sql)


if __name__ == "__main__":
    unittest.main()
