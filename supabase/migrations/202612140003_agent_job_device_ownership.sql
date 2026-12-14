-- Enforce that an agent job can only reference a device owned by the same user.
alter table public.agent_devices
    add constraint agent_devices_id_user_id_unique unique (id, user_id);

alter table public.agent_jobs
    add constraint agent_jobs_device_owner_fk
    foreign key (device_id, user_id)
    references public.agent_devices (id, user_id)
    on delete cascade;

drop policy if exists "agent_jobs_own" on public.agent_jobs;
create policy "agent_jobs_own" on public.agent_jobs
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (
        user_id = (select auth.uid())
        and exists (
            select 1 from public.agent_devices d
            where d.id = agent_jobs.device_id
              and d.user_id = (select auth.uid())
        )
    );

revoke all on function public.claim_next_agent_job(uuid) from public;
grant execute on function public.claim_next_agent_job(uuid) to authenticated;
