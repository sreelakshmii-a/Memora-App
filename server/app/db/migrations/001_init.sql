-- Supabase keeps extensions in their own schema, out of the public Data API.
create schema if not exists extensions;
create extension if not exists vector with schema extensions;

create table public.entries (
    id                uuid primary key default gen_random_uuid(),
    user_id           uuid not null,
    text              text not null,
    entry_date        date not null,          -- the user's local date, sent by the app
    created_at        timestamptz not null default now(),
    embedding         extensions.vector(768),
    extraction        jsonb,                  -- saved LLM output; the graph rebuilds from this
    extraction_status text not null default 'pending'
                      check (extraction_status in ('pending', 'done', 'failed')),
    attempts          int not null default 0,
    next_attempt_at   timestamptz not null default now(),
    last_error        text                    -- error type only, never entry text
);

-- Serves the timeline: one user's entries, newest first.
create index entries_user_date on public.entries (user_id, entry_date desc, created_at desc);

create table public.entity_aliases (
    user_id        uuid not null,
    kind           text not null check (kind in ('person', 'place', 'topic')),
    alias          text not null,
    canonical_name text not null,
    unique (user_id, kind, alias)
);

-- RLS on with no policies: the public Data API can read nothing. The backend's
-- privileged role bypasses RLS, so backend queries must still filter by user_id.
alter table public.entries enable row level security;
alter table public.entity_aliases enable row level security;
