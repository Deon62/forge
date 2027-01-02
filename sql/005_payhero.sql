-- Forge: lets a deposit record which service sent the prompt (Daraja or PayHero). Run after 002. Safe to run more than once.
alter table public.mpesa_deposits add column if not exists provider text not null default 'daraja' check (provider in ('daraja', 'payhero'));
alter table public.mpesa_deposits add column if not exists provider_reference text;
