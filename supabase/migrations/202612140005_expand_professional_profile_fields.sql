-- Expand the private user profile for factual AI-assisted proposal drafting.
-- Fields are empty/null until explicitly supplied and reviewed by the user.

alter table public.profiles
    add column if not exists experience_level text
        check (experience_level in ('entry','intermediate','expert')),
    add column if not exists english_level text
        check (english_level in ('beginner','basic','intermediate','advanced','fluent','native')),
    add column if not exists has_certifications boolean,
    add column if not exists service_categories jsonb not null default '[]'::jsonb
        check (jsonb_typeof(service_categories) = 'array'),
    add column if not exists skills jsonb not null default '[]'::jsonb
        check (jsonb_typeof(skills) = 'array'),
    add column if not exists work_history jsonb not null default '[]'::jsonb
        check (jsonb_typeof(work_history) = 'array'),
    add column if not exists certifications jsonb not null default '[]'::jsonb
        check (jsonb_typeof(certifications) = 'array'),
    add column if not exists portfolio_items jsonb not null default '[]'::jsonb
        check (jsonb_typeof(portfolio_items) = 'array'),
    add column if not exists profile_summary_en text not null default '',
    add column if not exists profile_summary_ar text not null default '',
    add column if not exists updated_at timestamptz not null default now();

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at before update on public.profiles
    for each row execute procedure public.set_updated_at();
