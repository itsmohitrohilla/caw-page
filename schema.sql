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

-- Comments from the page. Each one goes straight onto the wall; the admin page can hide it (shown = false).
create table if not exists public.caw_comments (
  id uuid primary key default gen_random_uuid(),
  name text not null check (length(name) between 1 and 40),
  email text not null check (length(email) <= 254),
  comment text not null check (length(comment) between 1 and 200),
  shown boolean not null default true,
  created_at timestamptz not null default now()
);
alter table public.caw_comments alter column shown set default true;
alter table public.caw_comments enable row level security;
revoke all on public.caw_comments from anon, authenticated;

-- What the visitor's connection and browser tell us, saved next to what they typed. No IP address.
alter table public.caw_early_access add column if not exists place text, add column if not exists timezone text,
  add column if not exists device text, add column if not exists language text, add column if not exists source text;
alter table public.caw_comments add column if not exists place text, add column if not exists timezone text,
  add column if not exists device text, add column if not exists language text, add column if not exists source text;
create index if not exists caw_comments_wall on public.caw_comments (created_at desc) where shown;

-- The hourly limits: a scrambled email or connection, how often it was used, and when it is free again.
create table if not exists public.caw_limits (
  key text primary key,
  hits int not null default 1,
  until timestamptz not null default now() + interval '1 hour'
);
alter table public.caw_limits enable row level security;
revoke all on public.caw_limits from anon, authenticated;
