-- Persist each user's decisions for real Upwork opportunities.
create table if not exists public.opportunity_decisions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    external_job_id text not null check (length(trim(external_job_id)) between 1 and 300),
    title text not null default '',
    status text not null check (status in ('interested', 'ignored')),
    job_url text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint opportunity_decisions_user_job_key unique (user_id, external_job_id)
);
create index if not exists opportunity_decisions_user_updated_idx
    on public.opportunity_decisions (user_id, updated_at desc);
alter table public.opportunity_decisions enable row level security;
drop policy if exists "opportunity_decisions_own" on public.opportunity_decisions;
create policy "opportunity_decisions_own" on public.opportunity_decisions
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));
grant select, insert, update, delete on public.opportunity_decisions to authenticated;
drop trigger if exists opportunity_decisions_set_updated_at on public.opportunity_decisions;
create trigger opportunity_decisions_set_updated_at before update on public.opportunity_decisions
    for each row execute procedure public.set_updated_at();