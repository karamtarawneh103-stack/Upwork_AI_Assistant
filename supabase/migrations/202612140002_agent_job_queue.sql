-- Per-user queue for read-only Upwork MCP searches executed by the user's Windows companion.
create table if not exists public.agent_jobs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    device_id uuid not null references public.agent_devices(id) on delete cascade,
    job_type text not null check (job_type = 'upwork_job_search'),
    status text not null default 'pending'
        check (status in ('pending', 'running', 'completed', 'failed', 'cancelled')),
    request_payload jsonb not null default '{}'::jsonb
        check (jsonb_typeof(request_payload) = 'object'),
    result_payload jsonb not null default '{}'::jsonb
        check (jsonb_typeof(result_payload) = 'object'),
    error_message text,
    created_at timestamptz not null default now(),
    claimed_at timestamptz,
    finished_at timestamptz
);

create index if not exists agent_jobs_user_status_created_idx
    on public.agent_jobs (user_id, status, created_at);

create index if not exists agent_jobs_device_status_created_idx
    on public.agent_jobs (device_id, status, created_at);

alter table public.agent_jobs enable row level security;

drop policy if exists "agent_jobs_own" on public.agent_jobs;
create policy "agent_jobs_own" on public.agent_jobs
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

grant select, insert, update on public.agent_jobs to authenticated;

-- Atomic claim: only the authenticated owner can claim a pending job for their active device.
create or replace function public.claim_next_agent_job(p_device_id uuid)
returns setof public.agent_jobs
language plpgsql
security invoker
set search_path = ''
as $$
declare
    v_user_id uuid := auth.uid();
begin
    if v_user_id is null then
        raise exception 'authentication required' using errcode = '28000';
    end if;

    if not exists (
        select 1 from public.agent_devices d
        where d.id = p_device_id
          and d.user_id = v_user_id
          and d.revoked_at is null
    ) then
        raise exception 'active device not found' using errcode = '42501';
    end if;

    return query
    with candidate as (
        select j.id
        from public.agent_jobs j
        where j.user_id = v_user_id
          and j.device_id = p_device_id
          and j.status = 'pending'
        order by j.created_at asc
        for update skip locked
        limit 1
    )
    update public.agent_jobs j
       set status = 'running',
           claimed_at = now()
      from candidate c
     where j.id = c.id
    returning j.*;
end;
$$;

grant execute on function public.claim_next_agent_job(uuid) to authenticated;
