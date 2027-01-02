-- Forge: create the two partner accounts and the shared partnership. Run after 001 and 002.
-- 1. Edit the four values marked EDIT below (emails and passwords).
-- 2. Paste into Supabase > SQL Editor > New query and Run.
-- Safe to run again: existing accounts are kept, and their passwords are reset to the values below.
-- Afterwards, in Authentication > Sign In / Providers, turn OFF "Allow new users to sign up".

create extension if not exists pgcrypto with schema extensions;

do $$
declare
  -- EDIT: the login for each partner. Passwords need at least 8 characters.
  dion_email text := 'dion@example.com';   -- EDIT
  dion_password text := 'CHANGE-ME-dion';  -- EDIT
  john_email text := 'john@example.com';   -- EDIT
  john_password text := 'CHANGE-ME-john';  -- EDIT

  pid uuid;
  dion_id uuid;
  john_id uuid;
begin
  if dion_email like '%@example.com' or john_email like '%@example.com'
     or dion_password like 'CHANGE-ME%' or john_password like 'CHANGE-ME%' then
    raise exception 'Edit the emails and passwords at the top of this script first.';
  end if;

  -- Creates the login (and its email identity) when it does not exist yet, otherwise resets the password.
  for i in 1..2 loop
    declare
      em text := case i when 1 then lower(dion_email) else lower(john_email) end;
      pw text := case i when 1 then dion_password else john_password end;
      nm text := case i when 1 then 'Dion' else 'John' end;
      uid uuid;
    begin
      select id into uid from auth.users where email = em;
      if uid is null then
        uid := gen_random_uuid();
        insert into auth.users (
          instance_id, id, aud, role, email, encrypted_password, email_confirmed_at,
          raw_app_meta_data, raw_user_meta_data, created_at, updated_at,
          confirmation_token, recovery_token, email_change_token_new, email_change, email_change_token_current,
          phone_change, phone_change_token, reauthentication_token
        ) values (
          '00000000-0000-0000-0000-000000000000', uid, 'authenticated', 'authenticated', em,
          extensions.crypt(pw, extensions.gen_salt('bf')), now(),
          '{"provider":"email","providers":["email"]}', jsonb_build_object('full_name', nm), now(), now(),
          '', '', '', '', '', '', '', ''
        );
        insert into auth.identities (id, user_id, provider_id, identity_data, provider, last_sign_in_at, created_at, updated_at)
        values (gen_random_uuid(), uid, uid::text, jsonb_build_object('sub', uid::text, 'email', em, 'email_verified', true), 'email', now(), now(), now());
      else
        update auth.users set encrypted_password = extensions.crypt(pw, extensions.gen_salt('bf')), email_confirmed_at = coalesce(email_confirmed_at, now()), updated_at = now() where id = uid;
      end if;
      if i = 1 then dion_id := uid; else john_id := uid; end if;
    end;
  end loop;

  -- One shared partnership with a seat for each partner.
  select partnership_id into pid from public.partnership_members where user_id = dion_id;
  if pid is null then
    insert into public.partnerships (name) values ('Forge') returning id into pid;
  end if;
  insert into public.partnership_members (partnership_id, user_id, partner) values (pid, dion_id, 'deon') on conflict do nothing;
  insert into public.partnership_members (partnership_id, user_id, partner) values (pid, john_id, 'john') on conflict do nothing;

  raise notice 'Done. Partnership id: %', pid;
end $$;

-- Only these two accounts may ever exist. This also blocks anyone calling the public sign-up endpoint.
create or replace function public.limit_to_two_users() returns trigger
language plpgsql security definer set search_path = public, auth as $$
begin
  if (select count(*) from auth.users) >= 2 then
    raise exception 'Sign-ups are closed. Forge has exactly two accounts.';
  end if;
  return new;
end $$;
drop trigger if exists limit_users on auth.users;
create trigger limit_users before insert on auth.users for each row execute function public.limit_to_two_users();
