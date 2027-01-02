-- Forge: table permissions. Fixes "permission denied for table partnership_members".
-- Supabase only lets the logged-in role (authenticated) touch a table once it has been granted access;
-- the row level security rules from 001/002 then decide which rows. Run this once. Safe to run again.

grant usage on schema public to anon, authenticated, service_role;

-- Logged-in partners: read their partnership, append to the ledger, start deposits.
grant select on public.partnerships to authenticated;
grant select on public.partnership_members to authenticated;
grant select, insert on public.ledger_events to authenticated;
grant select, insert on public.mpesa_deposits to authenticated;
grant select on public.profiles to authenticated;
grant update (avatar) on public.profiles to authenticated;

-- The backend's service key: completes deposits and writes the M-Pesa callback results.
grant all on all tables in schema public to service_role;
grant all on all sequences in schema public to service_role;
grant execute on all functions in schema public to service_role;

-- Nothing is open to people who are not logged in.
revoke all on public.partnerships, public.partnership_members, public.ledger_events, public.mpesa_deposits, public.profiles from anon;

-- The functions the app calls.
grant execute on function public.is_member(uuid) to authenticated;
grant execute on function public.create_partnership(text, text) to authenticated;
grant execute on function public.join_partnership(uuid, text) to authenticated;
