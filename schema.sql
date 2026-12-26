-- Early access emails and their codes, in the shared Supabase database. Safe to run again: npm run db
create table if not exists public.caw_early_access (
  email text primary key check (length(email) <= 254),
  created_at timestamptz not null default now()
);
-- Everyone gets their own code for 50% off. A repeated email keeps its first code, so it is one code per person.
-- Using it only once is the job of the checkout, which does not exist yet.
alter table public.caw_early_access add column if not exists code text not null unique
  default 'CAW-' || upper(substr(md5(gen_random_uuid()::text), 1, 5)) || '-' || upper(substr(md5(gen_random_uuid()::text), 1, 5));
-- Only the server's own database user may touch it: no policies, and nothing for Supabase's public API roles.
alter table public.caw_early_access enable row level security;
revoke all on public.caw_early_access from anon, authenticated;
