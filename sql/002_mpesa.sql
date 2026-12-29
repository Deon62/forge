-- Forge: M-Pesa deposits. Run after 001_core_schema.sql.
-- A row is created when an STK push is sent, and completed by Safaricom's callback (written by the backend with the service role).

create table if not exists public.mpesa_deposits (
  id uuid primary key default gen_random_uuid(),
  partnership_id uuid not null references public.partnerships (id),
  partner text not null check (partner in ('deon', 'john')),
  phone text not null,
  amount_kes integer not null check (amount_kes > 0),
  -- The financial account in the ledger this money should be allocated to once confirmed.
  target_account_id text not null,
  checkout_request_id text not null unique,
  merchant_request_id text,
  status text not null default 'pending' check (status in ('pending', 'success', 'failed', 'cancelled')),
  result_desc text,
  mpesa_receipt text unique,
  paid_amount numeric,
  -- Set by the app once the deposit has been posted to the ledger, so it is never posted twice.
  ledger_tx_id text,
  user_id uuid not null default auth.uid(),
  created_at timestamptz not null default now(),
  completed_at timestamptz
);
create index if not exists mpesa_deposits_partnership on public.mpesa_deposits (partnership_id, created_at desc);

alter table public.mpesa_deposits enable row level security;

drop policy if exists "members read deposits" on public.mpesa_deposits;
create policy "members read deposits" on public.mpesa_deposits for select using (public.is_member(partnership_id));

-- A partner may only start a deposit as themselves; status is always 'pending' until the callback completes it.
drop policy if exists "members start deposits" on public.mpesa_deposits;
create policy "members start deposits" on public.mpesa_deposits for insert with check (
  user_id = auth.uid()
  and status = 'pending'
  and exists (
    select 1 from public.partnership_members m
    where m.partnership_id = mpesa_deposits.partnership_id and m.user_id = auth.uid() and m.partner = mpesa_deposits.partner
  )
);
-- No update or delete policies: only the backend (service role) completes a deposit.
