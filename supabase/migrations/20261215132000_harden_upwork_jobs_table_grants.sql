-- Remove inherited broad table grants and re-allow only the intended user operations.
revoke all privileges on table public.upwork_jobs from public, anon, authenticated;
grant select on public.upwork_jobs to authenticated;
grant update (
    user_status, notes, ai_analysis, ai_score, proposal_drafts, is_archived
) on public.upwork_jobs to authenticated;
