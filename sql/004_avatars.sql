-- Forge: lets each partner save their chosen profile picture on their account. Safe to run more than once.
alter table public.profiles add column if not exists avatar text check (avatar in ('a1', 'a2', 'a3', 'a4', 'a5'));

drop policy if exists "update own profile" on public.profiles;
create policy "update own profile" on public.profiles for update using (id = auth.uid()) with check (id = auth.uid());

-- Only the picture can be changed from the app, nothing else on the profile.
revoke update on public.profiles from authenticated;
grant update (avatar) on public.profiles to authenticated;
