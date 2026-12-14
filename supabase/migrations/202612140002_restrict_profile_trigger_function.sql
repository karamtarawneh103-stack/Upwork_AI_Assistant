-- The profile creation function is invoked only by the auth.users trigger.
-- It must not be callable through the exposed public Data API.
revoke execute on function public.handle_new_upwork_user()
    from public, anon, authenticated;
