alter table public.profiles
  add column if not exists upwork_profile jsonb not null default '{}'::jsonb;

alter table public.profiles
  drop constraint if exists profiles_upwork_profile_object_check;

alter table public.profiles
  add constraint profiles_upwork_profile_object_check
  check (jsonb_typeof(upwork_profile) = 'object');
