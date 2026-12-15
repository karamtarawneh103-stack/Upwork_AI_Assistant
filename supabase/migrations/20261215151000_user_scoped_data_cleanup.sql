-- User-scoped, category-based cleanup. Authentication/profile/device preferences are never deleted here.
create or replace function public.delete_user_data_categories(p_categories text[])
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_category text;
  v_allowed text[] := array[
    'upwork_jobs','opportunity_decisions','search_history','proposals',
    'projects','clients','agent_activity','saved_searches','local_opportunities'
  ];
  v_counts jsonb := '{}'::jsonb;
  v_count bigint;
begin
  if v_user_id is null then
    raise exception 'authentication_required' using errcode = '42501';
  end if;
  if p_categories is null or cardinality(p_categories) = 0 then
    raise exception 'select_at_least_one_category' using errcode = '22023';
  end if;
  foreach v_category in array p_categories loop
    if not (v_category = any(v_allowed)) then
      raise exception 'unsupported_data_category' using errcode = '22023';
    end if;
  end loop;

  foreach v_category in array (select array_agg(distinct x) from unnest(p_categories) x) loop
    v_count := 0;
    if v_category = 'upwork_jobs' then
      delete from public.upwork_jobs where user_id = v_user_id;
      get diagnostics v_count = row_count;
    elsif v_category = 'opportunity_decisions' then
      delete from public.opportunity_decisions where user_id = v_user_id;
      get diagnostics v_count = row_count;
    elsif v_category = 'search_history' then
      delete from public.agent_sync_runs where user_id = v_user_id;
      get diagnostics v_count = row_count;
    elsif v_category = 'proposals' then
      delete from public.proposals where user_id = v_user_id;
      get diagnostics v_count = row_count;
    elsif v_category = 'projects' then
      delete from public.project_tasks where user_id = v_user_id;
      delete from public.projects where user_id = v_user_id;
      get diagnostics v_count = row_count;
    elsif v_category = 'clients' then
      delete from public.client_messages where user_id = v_user_id;
      delete from public.clients where user_id = v_user_id;
      get diagnostics v_count = row_count;
    elsif v_category = 'agent_activity' then
      delete from public.agent_jobs where user_id = v_user_id;
      get diagnostics v_count = row_count;
    elsif v_category = 'saved_searches' then
      delete from public.saved_searches where user_id = v_user_id;
      get diagnostics v_count = row_count;
    elsif v_category = 'local_opportunities' then
      delete from public.opportunities where user_id = v_user_id and source_type = 'user_local';
      get diagnostics v_count = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object(v_category, v_count);
  end loop;
  return jsonb_build_object('deleted', v_counts);
end;
$$;

revoke all on function public.delete_user_data_categories(text[]) from public, anon;
grant execute on function public.delete_user_data_categories(text[]) to authenticated;
