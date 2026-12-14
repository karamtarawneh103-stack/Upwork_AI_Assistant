-- Enforce ownership consistency across foreign-key relationships.
-- A user must not be able to attach their task to another user's project or
-- attach another user's opportunity to a project/proposal, even if an API
-- request accidentally supplies a foreign UUID.

alter table public.projects
    add constraint projects_id_user_id_key unique (id, user_id);
alter table public.opportunities
    add constraint opportunities_id_user_id_key unique (id, user_id);

alter table public.project_tasks
    drop constraint if exists project_tasks_project_id_fkey;
alter table public.project_tasks
    add constraint project_tasks_project_owner_fkey
    foreign key (project_id, user_id)
    references public.projects (id, user_id)
    on delete cascade;

alter table public.projects
    drop constraint if exists projects_opportunity_id_fkey;
alter table public.projects
    add constraint projects_opportunity_owner_fkey
    foreign key (opportunity_id, user_id)
    references public.opportunities (id, user_id)
    on delete set null (opportunity_id);

alter table public.proposals
    drop constraint if exists proposals_opportunity_id_fkey;
alter table public.proposals
    add constraint proposals_opportunity_owner_fkey
    foreign key (opportunity_id, user_id)
    references public.opportunities (id, user_id)
    on delete set null (opportunity_id);
