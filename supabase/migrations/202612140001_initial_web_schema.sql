-- Initial user-isolated schema for the Upwork AI Assistant web application.
-- Apply only to a dedicated Supabase project/database for this application.
-- Never reuse the Reels project's application tables for Upwork data.

create extension if not exists pgcrypto;

create table if not exists public.profiles (
    id uuid primary key references auth.users(id) on delete cascade,
    display_name text,
    preferred_language text not null default 'ar'
        check (preferred_language in ('ar', 'en')),
    created_at timestamptz not null default now()
);

create table if not exists public.saved_searches (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    name text not null check (length(trim(name)) between 1 and 120),
    filters jsonb not null default '{}'::jsonb
        check (jsonb_typeof(filters) = 'object'),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists saved_searches_user_updated_idx
    on public.saved_searches (user_id, updated_at desc);

create table if not exists public.opportunities (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    source_type text not null
        check (source_type in ('upwork_live', 'user_local')),
    external_id text,
    title text,
    description text,
    original_payload jsonb not null default '{}'::jsonb
        check (jsonb_typeof(original_payload) = 'object'),
    fetched_at timestamptz,
    created_at timestamptz not null default now(),
    constraint opportunities_external_id_required
        check (source_type <> 'upwork_live' or nullif(trim(external_id), '') is not null)
);

create unique index if not exists opportunities_user_live_external_id_idx
    on public.opportunities (user_id, external_id)
    where source_type = 'upwork_live';

create index if not exists opportunities_user_fetched_idx
    on public.opportunities (user_id, fetched_at desc);

create table if not exists public.agent_devices (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    device_name text not null check (length(trim(device_name)) between 1 and 120),
    last_seen_at timestamptz,
    revoked_at timestamptz,
    created_at timestamptz not null default now()
);

create index if not exists agent_devices_user_created_idx
    on public.agent_devices (user_id, created_at desc);

create table if not exists public.agent_sync_runs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    device_id uuid references public.agent_devices(id) on delete set null,
    status text not null
        check (status in ('queued', 'running', 'completed', 'failed', 'cancelled')),
    records_received integer not null default 0 check (records_received >= 0),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    message text,
    details jsonb not null default '{}'::jsonb
        check (jsonb_typeof(details) = 'object')
);

create index if not exists agent_sync_runs_user_started_idx
    on public.agent_sync_runs (user_id, started_at desc);

-- Create a private profile row when a user registers through Supabase Auth.
create or replace function public.handle_new_upwork_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    insert into public.profiles (id, display_name)
    values (new.id, nullif(new.raw_user_meta_data ->> 'display_name', ''))
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_upwork_auth_user_created on auth.users;
create trigger on_upwork_auth_user_created
    after insert on auth.users
    for each row execute procedure public.handle_new_upwork_user();

alter table public.profiles enable row level security;
alter table public.saved_searches enable row level security;
alter table public.opportunities enable row level security;
alter table public.agent_devices enable row level security;
alter table public.agent_sync_runs enable row level security;

drop policy if exists "profile_select_own" on public.profiles;
create policy "profile_select_own" on public.profiles
    for select to authenticated using (id = (select auth.uid()));
drop policy if exists "profile_update_own" on public.profiles;
create policy "profile_update_own" on public.profiles
    for update to authenticated
    using (id = (select auth.uid()))
    with check (id = (select auth.uid()));

drop policy if exists "saved_searches_own" on public.saved_searches;
create policy "saved_searches_own" on public.saved_searches
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

drop policy if exists "opportunities_own" on public.opportunities;
create policy "opportunities_own" on public.opportunities
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

drop policy if exists "agent_devices_own" on public.agent_devices;
create policy "agent_devices_own" on public.agent_devices
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

drop policy if exists "agent_sync_runs_own" on public.agent_sync_runs;
create policy "agent_sync_runs_own" on public.agent_sync_runs
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

grant select, update on public.profiles to authenticated;
grant select, insert, update, delete on
    public.saved_searches,
    public.opportunities,
    public.agent_devices,
    public.agent_sync_runs
to authenticated;


-- Keep updated_at current for saved-search edits.
create or replace function public.set_saved_search_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists saved_searches_set_updated_at on public.saved_searches;
create trigger saved_searches_set_updated_at
    before update on public.saved_searches
    for each row execute procedure public.set_saved_search_updated_at();
