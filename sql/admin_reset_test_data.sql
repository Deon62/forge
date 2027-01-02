-- DANGER: permanently deletes every ledger entry and every M-Pesa deposit record in the shared partnership.
-- Use it once to clear test data before you start for real. Accounts, logins and the partnership are kept.
-- Run in Supabase > SQL Editor. There is no undo.

truncate table public.ledger_events;   -- TRUNCATE skips the append-only row trigger on purpose
truncate table public.mpesa_deposits;
