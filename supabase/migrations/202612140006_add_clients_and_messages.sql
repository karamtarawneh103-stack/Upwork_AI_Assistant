-- User-isolated client records and message history.
-- This stores user-entered/copied content only; it never sends messages to Upwork.

create table if not exists public.clients (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    display_name text not null check (length(trim(display_name)) between 1 and 200),
    profile_url text,
    notes text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint clients_id_user_id_key unique (id, user_id)
);
create index if not exists clients_user_updated_idx
    on public.clients (user_id, updated_at desc);

create table if not exists public.client_messages (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    client_id uuid not null,
    direction text not null check (direction in ('inbound','outbound')),
    body_original text not null check (length(trim(body_original)) between 1 and 30000),
    language text,
    ai_summary text not null default '',
    suggested_reply_en text not null default '',
    suggested_reply_ar text not null default '',
    user_approved_at timestamptz,
    created_at timestamptz not null default now(),
    constraint client_messages_client_owner_fkey
        foreign key (client_id, user_id)
        references public.clients (id, user_id)
        on delete cascade
);
create index if not exists client_messages_user_client_created_idx
    on public.client_messages (user_id, client_id, created_at desc);

alter table public.clients enable row level security;
alter table public.client_messages enable row level security;

drop policy if exists "clients_own" on public.clients;
create policy "clients_own" on public.clients
    for all to authenticated using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));
drop policy if exists "client_messages_own" on public.client_messages;
create policy "client_messages_own" on public.client_messages
    for all to authenticated using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

grant select, insert, update, delete on public.clients, public.client_messages to authenticated;

drop trigger if exists clients_set_updated_at on public.clients;
create trigger clients_set_updated_at before update on public.clients
    for each row execute procedure public.set_updated_at();
