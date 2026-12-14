REVOKE ALL ON FUNCTION public.claim_next_agent_job(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.claim_next_agent_job(uuid) TO authenticated;
