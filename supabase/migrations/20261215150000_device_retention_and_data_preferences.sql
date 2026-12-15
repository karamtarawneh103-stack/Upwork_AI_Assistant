-- Per-user device retention and data-management preferences.
-- Existing application tables and core workflows are intentionally preserved.
begin;

alter table public.profiles
  add column if not exists device_retention_mode text not null default 'single'
  check (device_retention_mode in ('single', 'multiple'));

create table if not exists public.user_data_preferences (
  user_id uuid not null references auth.users(id) on delete cascade,
  category text not null check (category in (
    'upwork_jobs', 'opportunity_decisions', 'search_history',
    'proposals', 'projects', 'clients', 'agent_activity',
    'saved_searches', 'local_opportunities'
  )),
  keep_data boolean not null default true,
  retention_days integer check (retention_days is null or retention_days between 1 and 3650),
  updated_at timestamptz not null default now(),
  primary key (user_id, category)
);

alter table public.user_data_preferences enable row level security;
drop policy if exists user_data_preferences_own on public.user_data_preferences;
create policy user_data_preferences_own on public.user_data_preferences
  for all to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

grant select, insert, update, delete on public.user_data_preferences to authenticated;

-- Atomic device registration: in single-device mode, revoke previous devices
-- and cancel only queued work for those devices before registering this one.
create or replace function public.register_agent_device(
  p_device_name text
)
returns table(id uuid, device_name text, created_at timestamptz)
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_mode text;
begin
  if v_user_id is null then
    raise exception 'authentication_required' using errcode = '42501';
  end if;
  if p_device_name is null or length(trim(p_device_name)) not between 1 and 120 then
    raise exception 'invalid_device_name' using errcode = '22023';
  end if;

  select coalesce(p.device_retention_mode, 'single')
    into v_mode
    from public.profiles p
   where p.id = v_user_id
   for update;

  if coalesce(v_mode, 'single') = 'single' then
    update public.agent_devices d
       set revoked_at = now()
     where d.user_id = v_user_id
       and d.revoked_at is null;

    update public.agent_jobs j
       set status = 'cancelled',
           error_message = 'Device replaced by a new login.'
     where j.user_id = v_user_id
       and j.status = 'pending'
       and exists (
         select 1 from public.agent_devices d
          where d.id = j.device_id
            and d.user_id = v_user_id
            and d.revoked_at is not null
       );
  end if;

  return query
    insert into public.agent_devices(user_id, device_name)
    values (v_user_id, trim(p_device_name))
    returning public.agent_devices.id,
              public.agent_devices.device_name,
              public.agent_devices.created_at;
end;
$$;

revoke all on function public.register_agent_device(text) from public, anon;
grant execute on function public.register_agent_device(text) to authenticated;

commit;
