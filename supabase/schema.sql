    -- AgentClean: run this entire file in your Supabase project's SQL Editor.
    -- Supports a new installation and adds missing columns to an older installation.
    -- Dataset access is through the trusted backend service key only.
    begin;

    create table if not exists public.dataset_jobs (
        id uuid primary key,
        created_at timestamptz not null default now(),
        status text not null default 'uploaded',
        original_filename text not null,
        content_type text,
        row_count integer,
        column_count integer,
        original_profile jsonb,
        result_profile jsonb,
        original_storage_path text,
        cleaned_storage_path text,
        trace jsonb not null default '[]'::jsonb,
        actions jsonb not null default '[]'::jsonb,
        annotations jsonb not null default '[]'::jsonb,
        options jsonb not null default '{}'::jsonb,
        duration_ms double precision,
        completed_at timestamptz
    );

    -- Keep existing rows when upgrading the earlier MVP schema.
    alter table public.dataset_jobs
        add column if not exists created_at timestamptz not null default now(),
        add column if not exists status text not null default 'uploaded',
        add column if not exists original_filename text,
        add column if not exists content_type text,
        add column if not exists row_count integer,
        add column if not exists column_count integer,
        add column if not exists original_profile jsonb,
        add column if not exists result_profile jsonb,
        add column if not exists original_storage_path text,
        add column if not exists cleaned_storage_path text,
        add column if not exists trace jsonb not null default '[]'::jsonb,
        add column if not exists actions jsonb not null default '[]'::jsonb,
        add column if not exists annotations jsonb not null default '[]'::jsonb,
        add column if not exists options jsonb not null default '{}'::jsonb,
        add column if not exists duration_ms double precision,
        add column if not exists completed_at timestamptz;

    create index if not exists dataset_jobs_created_at_idx
        on public.dataset_jobs (created_at desc);

    -- No browser/client access policies: the local backend uses a service key.
    alter table public.dataset_jobs enable row level security;
    revoke all on table public.dataset_jobs from anon, authenticated;
    grant usage on schema public to service_role;
    grant select, insert, update, delete on table public.dataset_jobs to service_role;

    -- Default bucket expected by backend/supabase_store.py.
    -- If SUPABASE_STORAGE_BUCKET is customized, change both strings below to match.
    -- Do not impose an upload cap here: derived exports can exceed input file size.
    insert into storage.buckets (id, name, public)
    values ('dataagent-files', 'dataagent-files', false)
    on conflict (id) do update set public = false;

    notify pgrst, 'reload schema';
    commit;

    -- A successful run returns one table name and one private bucket.
    select to_regclass('public.dataset_jobs') as dataset_table;
    select id, name, public from storage.buckets where id = 'dataagent-files';

