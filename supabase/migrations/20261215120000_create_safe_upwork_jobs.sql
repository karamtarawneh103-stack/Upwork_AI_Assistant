-- Canonical, per-user Upwork job store. Existing tables and rows are untouched.
create table if not exists public.upwork_jobs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    upwork_job_id text not null check (length(trim(upwork_job_id)) between 1 and 300),
    title text not null,
    description_clean text not null default '',
    description_status text not null default 'missing'
        check (description_status in ('full', 'incomplete', 'missing')),
    published_at timestamptz,
    fetched_at timestamptz not null default now(),
    budget_type text check (budget_type in ('hourly', 'fixed')),
    budget_min numeric(14,2),
    budget_max numeric(14,2),
    proposals_min integer,
    proposals_max integer,
    proposals_label text,
    last_synced_at timestamptz not null default now(),
    client_verified boolean,
    client_rating numeric(3,2) check (client_rating between 0 and 5),
    client_reviews_count integer,
    client_country text,
    opportunity_score integer not null default 0 check (opportunity_score between 0 and 100),
    user_status text not null default 'new'
        check (user_status in ('new', 'interested', 'ignored', 'applied')),
    notes text not null default '',
    ai_analysis jsonb,
    ai_score numeric(5,2) check (ai_score between 0 and 100),
    proposal_drafts jsonb not null default '[]'::jsonb,
    is_archived boolean not null default false,
    source_payload jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint upwork_jobs_user_job_key unique (user_id, upwork_job_id)
);

create index if not exists upwork_jobs_user_published_idx
    on public.upwork_jobs (user_id, published_at desc);
create index if not exists upwork_jobs_user_proposals_idx
    on public.upwork_jobs (user_id, proposals_min);
create index if not exists upwork_jobs_user_score_idx
    on public.upwork_jobs (user_id, opportunity_score desc);
create index if not exists upwork_jobs_user_status_idx
    on public.upwork_jobs (user_id, user_status, is_archived);

alter table public.upwork_jobs enable row level security;

do $$
begin
    if not exists (select 1 from pg_policies where schemaname='public' and tablename='upwork_jobs' and policyname='upwork_jobs_select_own') then
        create policy upwork_jobs_select_own on public.upwork_jobs for select to authenticated using (user_id = (select auth.uid()));
    end if;
    drop policy if exists upwork_jobs_insert_own on public.upwork_jobs;
    if not exists (select 1 from pg_policies where schemaname='public' and tablename='upwork_jobs' and policyname='upwork_jobs_update_own') then
        create policy upwork_jobs_update_own on public.upwork_jobs for update to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
    end if;
end
$$;

-- Authenticated clients may read their own rows and update only user-owned fields.
-- Source-owned fields are writable only through the narrowly-scoped SECURITY DEFINER RPC.
revoke insert, update on table public.upwork_jobs from public, anon, authenticated;
-- Also clear any pre-existing column-level grants if this migration is reapplied
-- to a table that was created before the current privilege policy.
revoke update (
    id, user_id, upwork_job_id, title, description_clean, description_status,
    published_at, fetched_at, budget_type, budget_min, budget_max,
    proposals_min, proposals_max, proposals_label, last_synced_at,
    client_verified, client_rating, client_reviews_count, client_country,
    opportunity_score, source_payload, created_at, updated_at
) on public.upwork_jobs from public, anon, authenticated;
grant select on public.upwork_jobs to authenticated;
grant update (
    user_status, notes, ai_analysis, ai_score, proposal_drafts, is_archived
) on public.upwork_jobs to authenticated;

-- This RPC deliberately accepts no user-owned fields. On conflict it can update
-- only proposal competition metadata, last_synced_at, and a missing/incomplete
-- description. All protected fields retain their existing values.
-- Drop the earlier authenticated-user signature so no legacy overload remains callable.
drop function if exists public.safe_upsert_upwork_jobs(jsonb);
drop function if exists public.safe_upsert_upwork_jobs(uuid, jsonb);

create function public.safe_upsert_upwork_jobs(p_user_id uuid, p_jobs jsonb)
returns setof public.upwork_jobs
language plpgsql
security definer
set search_path = public
as $$
begin
    if coalesce(auth.role(), '') <> 'service_role' then
        raise exception 'Service role required';
    end if;
    if p_user_id is null then
        raise exception 'p_user_id is required';
    end if;
    if jsonb_typeof(p_jobs) is distinct from 'array' then
        raise exception 'p_jobs must be a JSON array';
    end if;
    if exists (
        select 1
        from jsonb_array_elements(p_jobs) as item(value)
        where coalesce(item.value->>'description_status', 'missing')
              not in ('full', 'incomplete', 'missing')
    ) then
        raise exception 'Invalid description_status';
    end if;
    if exists (
        select 1
        from jsonb_array_elements(p_jobs) as item(value)
        where item.value->>'description_status' = 'full'
          and nullif(trim(coalesce(item.value->>'description_clean', '')), '') is null
    ) then
        raise exception 'A full description must contain non-empty description_clean';
    end if;

    return query
    with raw_rows as (
        select value, ordinality
        from jsonb_array_elements(p_jobs) with ordinality
    ),
    parsed as (
        select r.ordinality, x.*
        from raw_rows r
        cross join lateral jsonb_to_record(r.value) as x(
            upwork_job_id text,
            title text,
            description_clean text,
            description_status text,
            published_at timestamptz,
            fetched_at timestamptz,
            budget_type text,
            budget_min numeric,
            budget_max numeric,
            proposals_min integer,
            proposals_max integer,
            proposals_label text,
            last_synced_at timestamptz,
            client_verified boolean,
            client_rating numeric,
            client_reviews_count integer,
            client_country text,
            opportunity_score integer,
            source_payload jsonb
        )
    ),
    deduplicated as (
        select distinct on (upwork_job_id) *
        from parsed
        where nullif(trim(upwork_job_id), '') is not null
          and nullif(trim(title), '') is not null
        order by upwork_job_id, ordinality desc
    )
    insert into public.upwork_jobs (
        user_id, upwork_job_id, title, description_clean, description_status,
        published_at, fetched_at, budget_type, budget_min, budget_max,
        proposals_min, proposals_max, proposals_label, last_synced_at,
        client_verified, client_rating, client_reviews_count, client_country,
        opportunity_score, source_payload
    )
    select
        p_user_id, upwork_job_id, title, coalesce(description_clean, ''),
        coalesce(description_status, 'missing'), published_at, coalesce(fetched_at, now()),
        budget_type, budget_min, budget_max, proposals_min, proposals_max,
        proposals_label, coalesce(last_synced_at, now()), client_verified,
        client_rating, client_reviews_count, client_country,
        greatest(0, least(100, coalesce(opportunity_score, 0))),
        coalesce(source_payload, '{}'::jsonb)
    from deduplicated
    on conflict (user_id, upwork_job_id) do update
    set
        proposals_min = excluded.proposals_min,
        proposals_max = excluded.proposals_max,
        proposals_label = excluded.proposals_label,
        last_synced_at = excluded.last_synced_at,
        description_clean = case
            when coalesce(public.upwork_jobs.description_clean, '') = ''
              or public.upwork_jobs.description_status = 'incomplete'
            then case when coalesce(excluded.description_clean, '') <> ''
                      then excluded.description_clean else public.upwork_jobs.description_clean end
            else public.upwork_jobs.description_clean
        end,
        description_status = case
            when (coalesce(public.upwork_jobs.description_clean, '') = ''
                  or public.upwork_jobs.description_status = 'incomplete')
             and coalesce(excluded.description_clean, '') <> ''
            then excluded.description_status
            else public.upwork_jobs.description_status
        end
    returning public.upwork_jobs.*;
end;
$$;

revoke all privileges on function public.safe_upsert_upwork_jobs(uuid, jsonb) from public, anon, authenticated;
grant execute on function public.safe_upsert_upwork_jobs(uuid, jsonb) to service_role;
