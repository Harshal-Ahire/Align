-- Run once in the Supabase SQL editor (or let docker-compose apply it to local Postgres).
-- The backend connects with the service/DB role (bypasses RLS); RLS protects direct client access.
create extension if not exists vector;

create table if not exists meetings (
  id text primary key, user_id text not null, owner_email text, title text, date text,
  attendees jsonb, summary text default '', transcript text, created_at timestamptz default now());
create table if not exists runs (
  id text primary key, meeting_id text references meetings(id) on delete cascade, user_id text not null,
  status text default 'running', verifier_enabled int default 1, stats jsonb, result jsonb, error text,
  created_at timestamptz default now(), updated_at timestamptz default now());
create table if not exists action_items (
  id text primary key, meeting_id text references meetings(id) on delete cascade, run_id text, user_id text not null,
  task text, owner text, deadline_text text, deadline text, quote text, speaker text, timestamp text,
  confidence double precision, status text, done int default 0, created_at timestamptz default now());
create table if not exists integrations (
  user_id text not null, provider text not null, data text, created_at timestamptz default now(),
  primary key (user_id, provider));
create table if not exists memories (
  meeting_id text primary key, user_id text, summary text, embedding vector(768), created_at timestamptz default now());

create index if not exists meetings_user on meetings(user_id);
create index if not exists items_user on action_items(user_id);
create index if not exists items_meeting on action_items(meeting_id);

-- Row level security: a signed-in user can only read their own rows through Supabase's public API.
alter table meetings enable row level security;
alter table runs enable row level security;
alter table action_items enable row level security;
alter table integrations enable row level security;  -- no policy: tokens are never readable from the browser
alter table memories enable row level security;
create policy "own meetings" on meetings for select using (user_id = auth.uid()::text);
create policy "own runs" on runs for select using (user_id = auth.uid()::text);
create policy "own items" on action_items for select using (user_id = auth.uid()::text);
create policy "own memories" on memories for select using (user_id = auth.uid()::text);
