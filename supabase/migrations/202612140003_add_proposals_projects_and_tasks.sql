-- User-isolated proposal drafting and collaborative project workspace.
-- No proposal can be submitted by this schema; approval is an explicit human step.

create table if not exists public.proposals (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    opportunity_id uuid references public.opportunities(id) on delete set null,
    title text not null check (length(trim(title)) between 1 and 500),
    cover_letter_en text not null default '',
    cover_letter_ar text not null default '',
    status text not null default 'draft'
        check (status in ('draft','review','approved','submitted','withdrawn')),
    approved_at timestamptz,
    submitted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index if not exists proposals_user_updated_idx
    on public.proposals (user_id, updated_at desc);

create table if not exists public.projects (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    opportunity_id uuid references public.opportunities(id) on delete set null,
    title text not null check (length(trim(title)) between 1 and 500),
    description text not null default '',
    status text not null default 'planning'
        check (status in ('planning','active','blocked','review','completed','archived')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index if not exists projects_user_updated_idx
    on public.projects (user_id, updated_at desc);

create table if not exists public.project_tasks (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    project_id uuid not null references public.projects(id) on delete cascade,
    title text not null check (length(trim(title)) between 1 and 500),
    description text not null default '',
    status text not null default 'todo'
        check (status in ('todo','in_progress','blocked','review','done')),
    human_approval_required boolean not null default false,
    approved_at timestamptz,
    sort_order integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index if not exists project_tasks_user_project_idx
    on public.project_tasks (user_id, project_id, sort_order);

alter table public.proposals enable row level security;
alter table public.projects enable row level security;
alter table public.project_tasks enable row level security;

drop policy if exists "proposals_own" on public.proposals;
create policy "proposals_own" on public.proposals
    for all to authenticated using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));
drop policy if exists "projects_own" on public.projects;
create policy "projects_own" on public.projects
    for all to authenticated using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));
drop policy if exists "project_tasks_own" on public.project_tasks;
create policy "project_tasks_own" on public.project_tasks
    for all to authenticated using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

grant select, insert, update, delete on
    public.proposals, public.projects, public.project_tasks to authenticated;

create or replace function public.set_updated_at()
returns trigger language plpgsql set search_path = '' as $$
begin
    new.updated_at = now();
    return new;
end;
$$;
revoke execute on function public.set_updated_at() from public, anon, authenticated;

drop trigger if exists proposals_set_updated_at on public.proposals;
create trigger proposals_set_updated_at before update on public.proposals
    for each row execute procedure public.set_updated_at();
drop trigger if exists projects_set_updated_at on public.projects;
create trigger projects_set_updated_at before update on public.projects
    for each row execute procedure public.set_updated_at();
drop trigger if exists project_tasks_set_updated_at on public.project_tasks;
create trigger project_tasks_set_updated_at before update on public.project_tasks
    for each row execute procedure public.set_updated_at();
