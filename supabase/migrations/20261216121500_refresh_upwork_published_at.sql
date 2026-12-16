-- Refresh the safe sync RPC so a newly verified Upwork publication timestamp
-- corrects an older mis-normalized value, while NULL never erases a known timestamp.
-- The RPC remains service-role-only and does not accept user-owned fields.
-- Reconcile existing rows from their preserved raw Upwork payload. Rows without
-- a recognized source publication field become NULL instead of retaining a
-- historical database/sync timestamp that may have been mistaken for posting time.
with source_dates as (
    select
        id,
        coalesce(
            source_payload->>'published_at',
            source_payload->>'publishedAt',
            source_payload->>'published_date',
            source_payload->>'publishedDate',
            source_payload->>'publishedDateTime',
            source_payload->>'publishedOn',
            source_payload->>'createdDateTime',
            source_payload->>'createdOn',
            source_payload->>'posted_at',
            source_payload->>'postedAt',
            source_payload #>> '{marketplaceJobPosting,publishedDateTime}',
            source_payload #>> '{marketplaceJobPosting,publishedOn}',
            source_payload #>> '{data,marketplaceJobPosting,publishedDateTime}',
            source_payload #>> '{data,marketplaceJobPosting,publishedOn}',
            source_payload #>> '{jobPosting,publishedDateTime}',
            source_payload #>> '{jobPosting,publishedOn}',
            source_payload #>> '{data,jobPosting,publishedDateTime}',
            source_payload #>> '{data,jobPosting,publishedOn}'
        ) as raw_published_at
    from public.upwork_jobs
)
update public.upwork_jobs as jobs
set published_at = case
    when source_dates.raw_published_at ~ '^\\d{13}create or replace function public.safe_upsert_upwork_jobs(p_user_id uuid, p_jobs jsonb)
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
        published_at = coalesce(excluded.published_at, public.upwork_jobs.published_at),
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

        then to_timestamp(source_dates.raw_published_at::numeric / 1000)
    when source_dates.raw_published_at ~ '^\\d{10}create or replace function public.safe_upsert_upwork_jobs(p_user_id uuid, p_jobs jsonb)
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
        published_at = coalesce(excluded.published_at, public.upwork_jobs.published_at),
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

        then to_timestamp(source_dates.raw_published_at::numeric)
    when source_dates.raw_published_at ~ '^\\d{4}-\\d{2}-\\d{2}T.*([zZ]|[+-]\\d{2}:?\\d{2})create or replace function public.safe_upsert_upwork_jobs(p_user_id uuid, p_jobs jsonb)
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
        published_at = coalesce(excluded.published_at, public.upwork_jobs.published_at),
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

        then source_dates.raw_published_at::timestamptz
    when source_dates.raw_published_at ~ '^\\d{4}-\\d{2}-\\d{2}T'
        then source_dates.raw_published_at::timestamp at time zone 'UTC'
    else null
end
from source_dates
where jobs.id = source_dates.id;

create or replace function public.safe_upsert_upwork_jobs(p_user_id uuid, p_jobs jsonb)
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
        published_at = coalesce(excluded.published_at, public.upwork_jobs.published_at),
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
