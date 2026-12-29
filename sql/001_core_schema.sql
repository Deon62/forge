-- Forge: core schema. Run this first, in the Supabase SQL editor (Dashboard > SQL Editor > New query).
-- Safe to run more than once.

-- 1. Profiles: one row per login, created automatically when you add a user in Authentication > Users.
create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  full_name text,
  created_at timestamptz not null default now()
);
alter table public.profiles enable row level security;
drop policy if exists "read own profile" on public.profiles;
create policy "read own profile" on public.profiles for select using (id = auth.uid());

create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, full_name) values (new.id, new.raw_user_meta_data ->> 'full_name')
  on conflict (id) do nothing;
  return new;
end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.handle_new_user();

-- 2. Partnerships and the two partner seats.
create table if not exists public.partnerships (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  created_at timestamptz not null default now()
);

create table if not exists public.partnership_members (
  partnership_id uuid not null references public.partnerships (id),
  user_id uuid not null references auth.users (id),
  partner text not null check (partner in ('deon', 'john')),
  joined_at timestamptz not null default now(),
  primary key (partnership_id, partner),
  unique (partnership_id, user_id)
);

-- 3. The ledger: an append-only log of events. Everything in the app is derived from it.
create table if not exists public.ledger_events (
  id text primary key,
  partnership_id uuid not null references public.partnerships (id),
  user_id uuid not null default auth.uid(),
  partner text not null check (partner in ('deon', 'john')),
  ts timestamptz not null,
  payload jsonb not null,
  created_at timestamptz not null default now()
);
create index if not exists ledger_events_partnership_ts on public.ledger_events (partnership_id, ts);

-- Posted history can never change: block updates and deletes for everyone, including the service role.
create or replace function public.forbid_event_changes() returns trigger
language plpgsql as $$
begin
  raise exception 'ledger_events is append-only';
end $$;
drop trigger if exists ledger_events_no_update on public.ledger_events;
create trigger ledger_events_no_update before update or delete on public.ledger_events
  for each row execute function public.forbid_event_changes();

-- 4. Row level security.
alter table public.partnerships enable row level security;
alter table public.partnership_members enable row level security;
alter table public.ledger_events enable row level security;

create or replace function public.is_member(pid uuid) returns boolean
language sql security definer set search_path = public stable as $$
  select exists (select 1 from public.partnership_members where partnership_id = pid and user_id = auth.uid());
$$;

drop policy if exists "members read partnership" on public.partnerships;
create policy "members read partnership" on public.partnerships for select using (public.is_member(id));
drop policy if exists "members read members" on public.partnership_members;
create policy "members read members" on public.partnership_members for select using (public.is_member(partnership_id));
drop policy if exists "members read events" on public.ledger_events;
create policy "members read events" on public.ledger_events for select using (public.is_member(partnership_id));
-- Events must be attributed to the seat the signed-in user holds.
drop policy if exists "members append events" on public.ledger_events;
create policy "members append events" on public.ledger_events for insert with check (
  user_id = auth.uid()
  and exists (
    select 1 from public.partnership_members m
    where m.partnership_id = ledger_events.partnership_id and m.user_id = auth.uid() and m.partner = ledger_events.partner
  )
);

-- 5. Creating and joining a partnership (only two seats exist: deon and john).
create or replace function public.create_partnership(p_name text, p_partner text) returns uuid
language plpgsql security definer set search_path = public as $$
declare pid uuid;
begin
  if auth.uid() is null then raise exception 'Sign in first'; end if;
  if p_partner not in ('deon', 'john') then raise exception 'Unknown partner seat'; end if;
  insert into public.partnerships (name) values (p_name) returning id into pid;
  insert into public.partnership_members (partnership_id, user_id, partner) values (pid, auth.uid(), p_partner);
  return pid;
end $$;

create or replace function public.join_partnership(p_id uuid, p_partner text) returns void
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then raise exception 'Sign in first'; end if;
  if p_partner not in ('deon', 'john') then raise exception 'Unknown partner seat'; end if;
  if not exists (select 1 from public.partnerships where id = p_id) then raise exception 'Partnership not found'; end if;
  insert into public.partnership_members (partnership_id, user_id, partner) values (p_id, auth.uid(), p_partner);
end $$;

grant execute on function public.create_partnership(text, text) to authenticated;
grant execute on function public.join_partnership(uuid, text) to authenticated;
