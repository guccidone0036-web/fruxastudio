-- Fruxa Studio core schema. This migration is intentionally stored in GitHub only.
-- It is NOT applied to the hosted Supabase project by this change.
create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

create table if not exists public.profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  plan text not null default 'free' check (plan in ('free', 'basic', 'premium')),
  free_seconds_used integer not null default 0 check (free_seconds_used >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.monthly_usage (
  user_id uuid not null references auth.users(id) on delete cascade,
  month_start date not null,
  generated_seconds integer not null default 0 check (generated_seconds >= 0),
  primary key (user_id, month_start)
);

create table if not exists public.generation_jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  month_start date not null,
  status text not null default 'reserved'
    check (status in ('reserved', 'queued', 'running', 'succeeded', 'failed', 'cancelled')),
  plan_at_reservation text not null check (plan_at_reservation in ('free', 'basic', 'premium')),
  reserved_audio_seconds integer not null check (reserved_audio_seconds > 0),
  actual_audio_seconds integer not null default 0 check (actual_audio_seconds >= 0),
  reserved_compute_usd numeric(12,6) not null check (reserved_compute_usd > 0),
  actual_compute_usd numeric(12,6) not null default 0 check (actual_compute_usd >= 0),
  device_hash text,
  error_code text,
  created_at timestamptz not null default now(),
  finished_at timestamptz
);

create index if not exists generation_jobs_user_month_idx
  on public.generation_jobs (user_id, month_start, status);

-- One lifetime free allowance per browser profile/device token, shared across accounts.
-- The raw random token never reaches the database; only its SHA-256 hash is stored.
create table if not exists public.device_free_usage (
  device_hash text primary key check (device_hash ~ '^[0-9a-f]{64}
create table if not exists public.compute_budget (
  month_start date primary key,
  cap_usd numeric(12,6) not null default 25.000000 check (cap_usd > 0),
  used_usd numeric(12,6) not null default 0 check (used_usd >= 0),
  reserved_usd numeric(12,6) not null default 0 check (reserved_usd >= 0),
  paused boolean not null default false,
  updated_at timestamptz not null default now()
);

create or replace function private.create_fruxa_profile()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (user_id, plan)
  values (new.id, 'free')
  on conflict (user_id) do nothing;
  return new;
end;
$$;

revoke all on function private.create_fruxa_profile() from public, anon, authenticated;

drop trigger if exists on_auth_user_created_fruxa_profile on auth.users;
create trigger on_auth_user_created_fruxa_profile
  after insert on auth.users
  for each row execute function private.create_fruxa_profile();

alter table public.profiles enable row level security;
alter table public.monthly_usage enable row level security;
alter table public.generation_jobs enable row level security;
alter table public.compute_budget enable row level security;

drop policy if exists "users_read_own_fruxa_profile" on public.profiles;
create policy "users_read_own_fruxa_profile"
  on public.profiles for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_usage" on public.monthly_usage;
create policy "users_read_own_fruxa_usage"
  on public.monthly_usage for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_jobs" on public.generation_jobs;
create policy "users_read_own_fruxa_jobs"
  on public.generation_jobs for select to authenticated
  using ((select auth.uid()) = user_id);

-- Clients may read only their own non-secret rows. All writes are server-side.
revoke all on public.profiles, public.monthly_usage, public.generation_jobs, public.compute_budget
  from anon, authenticated;
grant select on public.profiles, public.monthly_usage, public.generation_jobs to authenticated;
revoke all on public.compute_budget from anon, authenticated;

drop function if exists public.reserve_fruxa_generation(uuid, date, integer, numeric);

-- Authenticated users may ask for the shared quota of their current browser token.
-- The function exposes no other device rows and stores no account/device mapping.
create or replace function public.claim_fruxa_device(p_device_hash text)
returns integer
language plpgsql
security definer
set search_path = ''
as $
declare
  v_used integer;
begin
  if auth.uid() is null then
    raise exception 'authentication_required' using errcode = '42501';
  end if;
  if p_device_hash is null or p_device_hash !~ '^[0-9a-f]{64}
  p_user_id uuid,
  p_month_start date,
  p_audio_seconds integer,
  p_reserved_compute_usd numeric,
  p_device_hash text default null
)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_plan text;
  v_audio_limit integer;
  v_used_audio integer;
  v_free_used integer;
  v_reserved_audio integer;
  v_device_used integer;
  v_job_id uuid;
  v_budget public.compute_budget%rowtype;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_user_id is null or p_audio_seconds is null or p_audio_seconds <= 0
     or p_reserved_compute_usd is null or p_reserved_compute_usd <= 0 then
    raise exception 'invalid_reservation';
  end if;
  if p_month_start <> date_trunc('month', timezone('utc', now()))::date then
    raise exception 'invalid_usage_month';
  end if;

  select plan, free_seconds_used into v_plan, v_free_used
  from public.profiles
  where user_id = p_user_id
  for update;

  if not found then
    raise exception 'profile_not_found';
  end if;

  v_audio_limit := case v_plan
    when 'free' then 300
    when 'basic' then 3600
    when 'premium' then 8400
    else 0
  end;

  insert into public.monthly_usage (user_id, month_start)
  values (p_user_id, p_month_start)
  on conflict (user_id, month_start) do nothing;

  select generated_seconds into v_used_audio
  from public.monthly_usage
  where user_id = p_user_id and month_start = p_month_start
  for update;

  select coalesce(sum(reserved_audio_seconds), 0)::integer into v_reserved_audio
  from public.generation_jobs
  where user_id = p_user_id
    and month_start = p_month_start
    and status in ('reserved', 'queued', 'running');

  if v_plan = 'free' then
    if p_device_hash is null or p_device_hash !~ '^[0-9a-f]{64}
    raise exception 'monthly_audio_quota_exceeded';
  end if;

  insert into public.compute_budget (month_start)
  values (p_month_start)
  on conflict (month_start) do nothing;

  select * into v_budget
  from public.compute_budget
  where month_start = p_month_start
  for update;

  if v_budget.paused
     or v_budget.used_usd + v_budget.reserved_usd + p_reserved_compute_usd > v_budget.cap_usd then
    raise exception 'global_compute_budget_reached';
  end if;

  insert into public.generation_jobs (
    user_id, month_start, status, plan_at_reservation, reserved_audio_seconds, reserved_compute_usd, device_hash
  ) values (
    p_user_id, p_month_start, 'reserved', v_plan, p_audio_seconds, p_reserved_compute_usd,
    case when v_plan = 'free' then p_device_hash else null end
  ) returning id into v_job_id;

  update public.compute_budget
  set reserved_usd = reserved_usd + p_reserved_compute_usd,
      updated_at = now()
  where month_start = p_month_start;

  return v_job_id;
end;
$$;

create or replace function public.settle_fruxa_generation(
  p_job_id uuid,
  p_success boolean,
  p_actual_audio_seconds integer,
  p_actual_compute_usd numeric,
  p_error_code text default null
)
returns text
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_job public.generation_jobs%rowtype;
  v_final_status text;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_actual_audio_seconds is null or p_actual_audio_seconds < 0
     or p_actual_compute_usd is null or p_actual_compute_usd < 0 then
    raise exception 'invalid_settlement';
  end if;

  select * into v_job
  from public.generation_jobs
  where id = p_job_id
  for update;

  if not found or v_job.status not in ('reserved', 'queued', 'running') then
    raise exception 'job_not_active';
  end if;

  v_final_status := case
    when p_success and p_actual_audio_seconds <= v_job.reserved_audio_seconds then 'succeeded'
    else 'failed'
  end;

  update public.compute_budget
  set reserved_usd = greatest(0, reserved_usd - v_job.reserved_compute_usd),
      used_usd = used_usd + p_actual_compute_usd,
      paused = paused or (used_usd + p_actual_compute_usd >= cap_usd),
      updated_at = now()
  where month_start = v_job.month_start;

  update public.generation_jobs
  set status = v_final_status,
      actual_audio_seconds = case when v_final_status = 'succeeded' then p_actual_audio_seconds else 0 end,
      actual_compute_usd = p_actual_compute_usd,
      error_code = case when v_final_status = 'succeeded' then null else coalesce(p_error_code, 'generation_failed_or_audio_reservation_exceeded') end,
      finished_at = now()
  where id = p_job_id;

  if v_final_status = 'succeeded' then
    if v_job.plan_at_reservation = 'free' then
      update public.device_free_usage
      set free_seconds_used = free_seconds_used + p_actual_audio_seconds,
          updated_at = now()
      where device_hash = v_job.device_hash;
    else
      insert into public.monthly_usage (user_id, month_start, generated_seconds)
      values (v_job.user_id, v_job.month_start, p_actual_audio_seconds)
      on conflict (user_id, month_start)
      do update set generated_seconds = public.monthly_usage.generated_seconds + excluded.generated_seconds;
    end if;
  end if;

  return v_final_status;
end;
$$;

revoke all on function public.reserve_fruxa_generation(uuid, date, integer, numeric, text) from public, anon, authenticated;
revoke all on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) from public, anon, authenticated;
grant execute on function public.reserve_fruxa_generation(uuid, date, integer, numeric, text) to service_role;
grant execute on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) to service_role;

comment on table public.compute_budget is
  'Server-only monthly Modal compute ledger. Application pause at $25 is not a provider-side billing hard cap.';
),
  free_seconds_used integer not null default 0 check (free_seconds_used >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.device_free_usage enable row level security;
revoke all on public.device_free_usage from public, anon, authenticated;

create table if not exists public.compute_budget (
  month_start date primary key,
  cap_usd numeric(12,6) not null default 25.000000 check (cap_usd > 0),
  used_usd numeric(12,6) not null default 0 check (used_usd >= 0),
  reserved_usd numeric(12,6) not null default 0 check (reserved_usd >= 0),
  paused boolean not null default false,
  updated_at timestamptz not null default now()
);

create or replace function private.create_fruxa_profile()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (user_id, plan)
  values (new.id, 'free')
  on conflict (user_id) do nothing;
  return new;
end;
$$;

revoke all on function private.create_fruxa_profile() from public, anon, authenticated;

drop trigger if exists on_auth_user_created_fruxa_profile on auth.users;
create trigger on_auth_user_created_fruxa_profile
  after insert on auth.users
  for each row execute function private.create_fruxa_profile();

alter table public.profiles enable row level security;
alter table public.monthly_usage enable row level security;
alter table public.generation_jobs enable row level security;
alter table public.compute_budget enable row level security;

drop policy if exists "users_read_own_fruxa_profile" on public.profiles;
create policy "users_read_own_fruxa_profile"
  on public.profiles for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_usage" on public.monthly_usage;
create policy "users_read_own_fruxa_usage"
  on public.monthly_usage for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_jobs" on public.generation_jobs;
create policy "users_read_own_fruxa_jobs"
  on public.generation_jobs for select to authenticated
  using ((select auth.uid()) = user_id);

-- Clients may read only their own non-secret rows. All writes are server-side.
revoke all on public.profiles, public.monthly_usage, public.generation_jobs, public.compute_budget
  from anon, authenticated;
grant select on public.profiles, public.monthly_usage, public.generation_jobs to authenticated;
revoke all on public.compute_budget from anon, authenticated;

create or replace function public.reserve_fruxa_generation(
  p_user_id uuid,
  p_month_start date,
  p_audio_seconds integer,
  p_reserved_compute_usd numeric
)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_plan text;
  v_audio_limit integer;
  v_used_audio integer;
  v_free_used integer;
  v_reserved_audio integer;
  v_job_id uuid;
  v_budget public.compute_budget%rowtype;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_user_id is null or p_audio_seconds is null or p_audio_seconds <= 0
     or p_reserved_compute_usd is null or p_reserved_compute_usd <= 0 then
    raise exception 'invalid_reservation';
  end if;
  if p_month_start <> date_trunc('month', timezone('utc', now()))::date then
    raise exception 'invalid_usage_month';
  end if;

  select plan, free_seconds_used into v_plan, v_free_used
  from public.profiles
  where user_id = p_user_id
  for update;

  if not found then
    raise exception 'profile_not_found';
  end if;

  v_audio_limit := case v_plan
    when 'free' then 300
    when 'basic' then 3600
    when 'premium' then 8400
    else 0
  end;

  insert into public.monthly_usage (user_id, month_start)
  values (p_user_id, p_month_start)
  on conflict (user_id, month_start) do nothing;

  select generated_seconds into v_used_audio
  from public.monthly_usage
  where user_id = p_user_id and month_start = p_month_start
  for update;

  select coalesce(sum(reserved_audio_seconds), 0)::integer into v_reserved_audio
  from public.generation_jobs
  where user_id = p_user_id
    and month_start = p_month_start
    and status in ('reserved', 'queued', 'running');

  if v_plan = 'free' then
    if v_free_used + v_reserved_audio + p_audio_seconds > v_audio_limit then
      raise exception 'free_lifetime_audio_quota_exceeded';
    end if;
  elsif v_used_audio + v_reserved_audio + p_audio_seconds > v_audio_limit then
    raise exception 'monthly_audio_quota_exceeded';
  end if;

  insert into public.compute_budget (month_start)
  values (p_month_start)
  on conflict (month_start) do nothing;

  select * into v_budget
  from public.compute_budget
  where month_start = p_month_start
  for update;

  if v_budget.paused
     or v_budget.used_usd + v_budget.reserved_usd + p_reserved_compute_usd > v_budget.cap_usd then
    raise exception 'global_compute_budget_reached';
  end if;

  insert into public.generation_jobs (
    user_id, month_start, status, plan_at_reservation, reserved_audio_seconds, reserved_compute_usd
  ) values (
    p_user_id, p_month_start, 'reserved', v_plan, p_audio_seconds, p_reserved_compute_usd
  ) returning id into v_job_id;

  update public.compute_budget
  set reserved_usd = reserved_usd + p_reserved_compute_usd,
      updated_at = now()
  where month_start = p_month_start;

  return v_job_id;
end;
$$;

create or replace function public.settle_fruxa_generation(
  p_job_id uuid,
  p_success boolean,
  p_actual_audio_seconds integer,
  p_actual_compute_usd numeric,
  p_error_code text default null
)
returns text
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_job public.generation_jobs%rowtype;
  v_final_status text;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_actual_audio_seconds is null or p_actual_audio_seconds < 0
     or p_actual_compute_usd is null or p_actual_compute_usd < 0 then
    raise exception 'invalid_settlement';
  end if;

  select * into v_job
  from public.generation_jobs
  where id = p_job_id
  for update;

  if not found or v_job.status not in ('reserved', 'queued', 'running') then
    raise exception 'job_not_active';
  end if;

  v_final_status := case
    when p_success and p_actual_audio_seconds <= v_job.reserved_audio_seconds then 'succeeded'
    else 'failed'
  end;

  update public.compute_budget
  set reserved_usd = greatest(0, reserved_usd - v_job.reserved_compute_usd),
      used_usd = used_usd + p_actual_compute_usd,
      paused = paused or (used_usd + p_actual_compute_usd >= cap_usd),
      updated_at = now()
  where month_start = v_job.month_start;

  update public.generation_jobs
  set status = v_final_status,
      actual_audio_seconds = case when v_final_status = 'succeeded' then p_actual_audio_seconds else 0 end,
      actual_compute_usd = p_actual_compute_usd,
      error_code = case when v_final_status = 'succeeded' then null else coalesce(p_error_code, 'generation_failed_or_audio_reservation_exceeded') end,
      finished_at = now()
  where id = p_job_id;

  if v_final_status = 'succeeded' then
    if v_job.plan_at_reservation = 'free' then
      update public.profiles
      set free_seconds_used = free_seconds_used + p_actual_audio_seconds,
          updated_at = now()
      where user_id = v_job.user_id;
    else
      insert into public.monthly_usage (user_id, month_start, generated_seconds)
      values (v_job.user_id, v_job.month_start, p_actual_audio_seconds)
      on conflict (user_id, month_start)
      do update set generated_seconds = public.monthly_usage.generated_seconds + excluded.generated_seconds;
    end if;
  end if;

  return v_final_status;
end;
$$;

revoke all on function public.reserve_fruxa_generation(uuid, date, integer, numeric) from public, anon, authenticated;
revoke all on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) from public, anon, authenticated;
grant execute on function public.reserve_fruxa_generation(uuid, date, integer, numeric) to service_role;
grant execute on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) to service_role;

comment on table public.compute_budget is
  'Server-only monthly Modal compute ledger. Application pause at $25 is not a provider-side billing hard cap.';
 then
      raise exception 'device_id_required';
    end if;
    insert into public.device_free_usage (device_hash)
    values (p_device_hash) on conflict (device_hash) do nothing;
    select free_seconds_used into v_device_used
    from public.device_free_usage where device_hash = p_device_hash for update;
    select coalesce(sum(reserved_audio_seconds), 0)::integer into v_reserved_audio
    from public.generation_jobs
    where device_hash = p_device_hash and plan_at_reservation = 'free'
      and status in ('reserved', 'queued', 'running');
    if v_device_used + v_reserved_audio + p_audio_seconds > v_audio_limit then
      raise exception 'free_device_lifetime_audio_quota_exceeded';
    end if;
  elsif v_used_audio + v_reserved_audio + p_audio_seconds > v_audio_limit then
    raise exception 'monthly_audio_quota_exceeded';
  end if;

  insert into public.compute_budget (month_start)
  values (p_month_start)
  on conflict (month_start) do nothing;

  select * into v_budget
  from public.compute_budget
  where month_start = p_month_start
  for update;

  if v_budget.paused
     or v_budget.used_usd + v_budget.reserved_usd + p_reserved_compute_usd > v_budget.cap_usd then
    raise exception 'global_compute_budget_reached';
  end if;

  insert into public.generation_jobs (
    user_id, month_start, status, plan_at_reservation, reserved_audio_seconds, reserved_compute_usd
  ) values (
    p_user_id, p_month_start, 'reserved', v_plan, p_audio_seconds, p_reserved_compute_usd
  ) returning id into v_job_id;

  update public.compute_budget
  set reserved_usd = reserved_usd + p_reserved_compute_usd,
      updated_at = now()
  where month_start = p_month_start;

  return v_job_id;
end;
$$;

create or replace function public.settle_fruxa_generation(
  p_job_id uuid,
  p_success boolean,
  p_actual_audio_seconds integer,
  p_actual_compute_usd numeric,
  p_error_code text default null
)
returns text
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_job public.generation_jobs%rowtype;
  v_final_status text;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_actual_audio_seconds is null or p_actual_audio_seconds < 0
     or p_actual_compute_usd is null or p_actual_compute_usd < 0 then
    raise exception 'invalid_settlement';
  end if;

  select * into v_job
  from public.generation_jobs
  where id = p_job_id
  for update;

  if not found or v_job.status not in ('reserved', 'queued', 'running') then
    raise exception 'job_not_active';
  end if;

  v_final_status := case
    when p_success and p_actual_audio_seconds <= v_job.reserved_audio_seconds then 'succeeded'
    else 'failed'
  end;

  update public.compute_budget
  set reserved_usd = greatest(0, reserved_usd - v_job.reserved_compute_usd),
      used_usd = used_usd + p_actual_compute_usd,
      paused = paused or (used_usd + p_actual_compute_usd >= cap_usd),
      updated_at = now()
  where month_start = v_job.month_start;

  update public.generation_jobs
  set status = v_final_status,
      actual_audio_seconds = case when v_final_status = 'succeeded' then p_actual_audio_seconds else 0 end,
      actual_compute_usd = p_actual_compute_usd,
      error_code = case when v_final_status = 'succeeded' then null else coalesce(p_error_code, 'generation_failed_or_audio_reservation_exceeded') end,
      finished_at = now()
  where id = p_job_id;

  if v_final_status = 'succeeded' then
    if v_job.plan_at_reservation = 'free' then
      update public.profiles
      set free_seconds_used = free_seconds_used + p_actual_audio_seconds,
          updated_at = now()
      where user_id = v_job.user_id;
    else
      insert into public.monthly_usage (user_id, month_start, generated_seconds)
      values (v_job.user_id, v_job.month_start, p_actual_audio_seconds)
      on conflict (user_id, month_start)
      do update set generated_seconds = public.monthly_usage.generated_seconds + excluded.generated_seconds;
    end if;
  end if;

  return v_final_status;
end;
$$;

revoke all on function public.reserve_fruxa_generation(uuid, date, integer, numeric) from public, anon, authenticated;
revoke all on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) from public, anon, authenticated;
grant execute on function public.reserve_fruxa_generation(uuid, date, integer, numeric) to service_role;
grant execute on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) to service_role;

comment on table public.compute_budget is
  'Server-only monthly Modal compute ledger. Application pause at $25 is not a provider-side billing hard cap.';
),
  free_seconds_used integer not null default 0 check (free_seconds_used >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.device_free_usage enable row level security;
revoke all on public.device_free_usage from public, anon, authenticated;

create table if not exists public.compute_budget (
  month_start date primary key,
  cap_usd numeric(12,6) not null default 25.000000 check (cap_usd > 0),
  used_usd numeric(12,6) not null default 0 check (used_usd >= 0),
  reserved_usd numeric(12,6) not null default 0 check (reserved_usd >= 0),
  paused boolean not null default false,
  updated_at timestamptz not null default now()
);

create or replace function private.create_fruxa_profile()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (user_id, plan)
  values (new.id, 'free')
  on conflict (user_id) do nothing;
  return new;
end;
$$;

revoke all on function private.create_fruxa_profile() from public, anon, authenticated;

drop trigger if exists on_auth_user_created_fruxa_profile on auth.users;
create trigger on_auth_user_created_fruxa_profile
  after insert on auth.users
  for each row execute function private.create_fruxa_profile();

alter table public.profiles enable row level security;
alter table public.monthly_usage enable row level security;
alter table public.generation_jobs enable row level security;
alter table public.compute_budget enable row level security;

drop policy if exists "users_read_own_fruxa_profile" on public.profiles;
create policy "users_read_own_fruxa_profile"
  on public.profiles for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_usage" on public.monthly_usage;
create policy "users_read_own_fruxa_usage"
  on public.monthly_usage for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_jobs" on public.generation_jobs;
create policy "users_read_own_fruxa_jobs"
  on public.generation_jobs for select to authenticated
  using ((select auth.uid()) = user_id);

-- Clients may read only their own non-secret rows. All writes are server-side.
revoke all on public.profiles, public.monthly_usage, public.generation_jobs, public.compute_budget
  from anon, authenticated;
grant select on public.profiles, public.monthly_usage, public.generation_jobs to authenticated;
revoke all on public.compute_budget from anon, authenticated;

create or replace function public.reserve_fruxa_generation(
  p_user_id uuid,
  p_month_start date,
  p_audio_seconds integer,
  p_reserved_compute_usd numeric
)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_plan text;
  v_audio_limit integer;
  v_used_audio integer;
  v_free_used integer;
  v_reserved_audio integer;
  v_job_id uuid;
  v_budget public.compute_budget%rowtype;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_user_id is null or p_audio_seconds is null or p_audio_seconds <= 0
     or p_reserved_compute_usd is null or p_reserved_compute_usd <= 0 then
    raise exception 'invalid_reservation';
  end if;
  if p_month_start <> date_trunc('month', timezone('utc', now()))::date then
    raise exception 'invalid_usage_month';
  end if;

  select plan, free_seconds_used into v_plan, v_free_used
  from public.profiles
  where user_id = p_user_id
  for update;

  if not found then
    raise exception 'profile_not_found';
  end if;

  v_audio_limit := case v_plan
    when 'free' then 300
    when 'basic' then 3600
    when 'premium' then 8400
    else 0
  end;

  insert into public.monthly_usage (user_id, month_start)
  values (p_user_id, p_month_start)
  on conflict (user_id, month_start) do nothing;

  select generated_seconds into v_used_audio
  from public.monthly_usage
  where user_id = p_user_id and month_start = p_month_start
  for update;

  select coalesce(sum(reserved_audio_seconds), 0)::integer into v_reserved_audio
  from public.generation_jobs
  where user_id = p_user_id
    and month_start = p_month_start
    and status in ('reserved', 'queued', 'running');

  if v_plan = 'free' then
    if v_free_used + v_reserved_audio + p_audio_seconds > v_audio_limit then
      raise exception 'free_lifetime_audio_quota_exceeded';
    end if;
  elsif v_used_audio + v_reserved_audio + p_audio_seconds > v_audio_limit then
    raise exception 'monthly_audio_quota_exceeded';
  end if;

  insert into public.compute_budget (month_start)
  values (p_month_start)
  on conflict (month_start) do nothing;

  select * into v_budget
  from public.compute_budget
  where month_start = p_month_start
  for update;

  if v_budget.paused
     or v_budget.used_usd + v_budget.reserved_usd + p_reserved_compute_usd > v_budget.cap_usd then
    raise exception 'global_compute_budget_reached';
  end if;

  insert into public.generation_jobs (
    user_id, month_start, status, plan_at_reservation, reserved_audio_seconds, reserved_compute_usd
  ) values (
    p_user_id, p_month_start, 'reserved', v_plan, p_audio_seconds, p_reserved_compute_usd
  ) returning id into v_job_id;

  update public.compute_budget
  set reserved_usd = reserved_usd + p_reserved_compute_usd,
      updated_at = now()
  where month_start = p_month_start;

  return v_job_id;
end;
$$;

create or replace function public.settle_fruxa_generation(
  p_job_id uuid,
  p_success boolean,
  p_actual_audio_seconds integer,
  p_actual_compute_usd numeric,
  p_error_code text default null
)
returns text
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_job public.generation_jobs%rowtype;
  v_final_status text;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_actual_audio_seconds is null or p_actual_audio_seconds < 0
     or p_actual_compute_usd is null or p_actual_compute_usd < 0 then
    raise exception 'invalid_settlement';
  end if;

  select * into v_job
  from public.generation_jobs
  where id = p_job_id
  for update;

  if not found or v_job.status not in ('reserved', 'queued', 'running') then
    raise exception 'job_not_active';
  end if;

  v_final_status := case
    when p_success and p_actual_audio_seconds <= v_job.reserved_audio_seconds then 'succeeded'
    else 'failed'
  end;

  update public.compute_budget
  set reserved_usd = greatest(0, reserved_usd - v_job.reserved_compute_usd),
      used_usd = used_usd + p_actual_compute_usd,
      paused = paused or (used_usd + p_actual_compute_usd >= cap_usd),
      updated_at = now()
  where month_start = v_job.month_start;

  update public.generation_jobs
  set status = v_final_status,
      actual_audio_seconds = case when v_final_status = 'succeeded' then p_actual_audio_seconds else 0 end,
      actual_compute_usd = p_actual_compute_usd,
      error_code = case when v_final_status = 'succeeded' then null else coalesce(p_error_code, 'generation_failed_or_audio_reservation_exceeded') end,
      finished_at = now()
  where id = p_job_id;

  if v_final_status = 'succeeded' then
    if v_job.plan_at_reservation = 'free' then
      update public.profiles
      set free_seconds_used = free_seconds_used + p_actual_audio_seconds,
          updated_at = now()
      where user_id = v_job.user_id;
    else
      insert into public.monthly_usage (user_id, month_start, generated_seconds)
      values (v_job.user_id, v_job.month_start, p_actual_audio_seconds)
      on conflict (user_id, month_start)
      do update set generated_seconds = public.monthly_usage.generated_seconds + excluded.generated_seconds;
    end if;
  end if;

  return v_final_status;
end;
$$;

revoke all on function public.reserve_fruxa_generation(uuid, date, integer, numeric) from public, anon, authenticated;
revoke all on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) from public, anon, authenticated;
grant execute on function public.reserve_fruxa_generation(uuid, date, integer, numeric) to service_role;
grant execute on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) to service_role;

comment on table public.compute_budget is
  'Server-only monthly Modal compute ledger. Application pause at $25 is not a provider-side billing hard cap.';
 then
    raise exception 'invalid_device_id';
  end if;
  insert into public.device_free_usage (device_hash)
  values (p_device_hash) on conflict (device_hash) do nothing;
  select free_seconds_used into v_used
  from public.device_free_usage where device_hash = p_device_hash;
  return coalesce(v_used, 0);
end;
$;
revoke all on function public.claim_fruxa_device(text) from public, anon;
grant execute on function public.claim_fruxa_device(text) to authenticated;

drop function if exists public.reserve_fruxa_generation(uuid, date, integer, numeric);
create or replace function public.reserve_fruxa_generation(
  p_user_id uuid,
  p_month_start date,
  p_audio_seconds integer,
  p_reserved_compute_usd numeric,
  p_device_hash text default null
)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_plan text;
  v_audio_limit integer;
  v_used_audio integer;
  v_free_used integer;
  v_reserved_audio integer;
  v_device_used integer;
  v_job_id uuid;
  v_budget public.compute_budget%rowtype;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_user_id is null or p_audio_seconds is null or p_audio_seconds <= 0
     or p_reserved_compute_usd is null or p_reserved_compute_usd <= 0 then
    raise exception 'invalid_reservation';
  end if;
  if p_month_start <> date_trunc('month', timezone('utc', now()))::date then
    raise exception 'invalid_usage_month';
  end if;

  select plan, free_seconds_used into v_plan, v_free_used
  from public.profiles
  where user_id = p_user_id
  for update;

  if not found then
    raise exception 'profile_not_found';
  end if;

  v_audio_limit := case v_plan
    when 'free' then 300
    when 'basic' then 3600
    when 'premium' then 8400
    else 0
  end;

  insert into public.monthly_usage (user_id, month_start)
  values (p_user_id, p_month_start)
  on conflict (user_id, month_start) do nothing;

  select generated_seconds into v_used_audio
  from public.monthly_usage
  where user_id = p_user_id and month_start = p_month_start
  for update;

  select coalesce(sum(reserved_audio_seconds), 0)::integer into v_reserved_audio
  from public.generation_jobs
  where user_id = p_user_id
    and month_start = p_month_start
    and status in ('reserved', 'queued', 'running');

  if v_plan = 'free' then
    if p_device_hash is null or p_device_hash !~ '^[0-9a-f]{64}
    raise exception 'monthly_audio_quota_exceeded';
  end if;

  insert into public.compute_budget (month_start)
  values (p_month_start)
  on conflict (month_start) do nothing;

  select * into v_budget
  from public.compute_budget
  where month_start = p_month_start
  for update;

  if v_budget.paused
     or v_budget.used_usd + v_budget.reserved_usd + p_reserved_compute_usd > v_budget.cap_usd then
    raise exception 'global_compute_budget_reached';
  end if;

  insert into public.generation_jobs (
    user_id, month_start, status, plan_at_reservation, reserved_audio_seconds, reserved_compute_usd, device_hash
  ) values (
    p_user_id, p_month_start, 'reserved', v_plan, p_audio_seconds, p_reserved_compute_usd,
    case when v_plan = 'free' then p_device_hash else null end
  ) returning id into v_job_id;

  update public.compute_budget
  set reserved_usd = reserved_usd + p_reserved_compute_usd,
      updated_at = now()
  where month_start = p_month_start;

  return v_job_id;
end;
$$;

create or replace function public.settle_fruxa_generation(
  p_job_id uuid,
  p_success boolean,
  p_actual_audio_seconds integer,
  p_actual_compute_usd numeric,
  p_error_code text default null
)
returns text
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_job public.generation_jobs%rowtype;
  v_final_status text;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_actual_audio_seconds is null or p_actual_audio_seconds < 0
     or p_actual_compute_usd is null or p_actual_compute_usd < 0 then
    raise exception 'invalid_settlement';
  end if;

  select * into v_job
  from public.generation_jobs
  where id = p_job_id
  for update;

  if not found or v_job.status not in ('reserved', 'queued', 'running') then
    raise exception 'job_not_active';
  end if;

  v_final_status := case
    when p_success and p_actual_audio_seconds <= v_job.reserved_audio_seconds then 'succeeded'
    else 'failed'
  end;

  update public.compute_budget
  set reserved_usd = greatest(0, reserved_usd - v_job.reserved_compute_usd),
      used_usd = used_usd + p_actual_compute_usd,
      paused = paused or (used_usd + p_actual_compute_usd >= cap_usd),
      updated_at = now()
  where month_start = v_job.month_start;

  update public.generation_jobs
  set status = v_final_status,
      actual_audio_seconds = case when v_final_status = 'succeeded' then p_actual_audio_seconds else 0 end,
      actual_compute_usd = p_actual_compute_usd,
      error_code = case when v_final_status = 'succeeded' then null else coalesce(p_error_code, 'generation_failed_or_audio_reservation_exceeded') end,
      finished_at = now()
  where id = p_job_id;

  if v_final_status = 'succeeded' then
    if v_job.plan_at_reservation = 'free' then
      update public.device_free_usage
      set free_seconds_used = free_seconds_used + p_actual_audio_seconds,
          updated_at = now()
      where device_hash = v_job.device_hash;
    else
      insert into public.monthly_usage (user_id, month_start, generated_seconds)
      values (v_job.user_id, v_job.month_start, p_actual_audio_seconds)
      on conflict (user_id, month_start)
      do update set generated_seconds = public.monthly_usage.generated_seconds + excluded.generated_seconds;
    end if;
  end if;

  return v_final_status;
end;
$$;

revoke all on function public.reserve_fruxa_generation(uuid, date, integer, numeric, text) from public, anon, authenticated;
revoke all on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) from public, anon, authenticated;
grant execute on function public.reserve_fruxa_generation(uuid, date, integer, numeric, text) to service_role;
grant execute on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) to service_role;

comment on table public.compute_budget is
  'Server-only monthly Modal compute ledger. Application pause at $25 is not a provider-side billing hard cap.';
),
  free_seconds_used integer not null default 0 check (free_seconds_used >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.device_free_usage enable row level security;
revoke all on public.device_free_usage from public, anon, authenticated;

create table if not exists public.compute_budget (
  month_start date primary key,
  cap_usd numeric(12,6) not null default 25.000000 check (cap_usd > 0),
  used_usd numeric(12,6) not null default 0 check (used_usd >= 0),
  reserved_usd numeric(12,6) not null default 0 check (reserved_usd >= 0),
  paused boolean not null default false,
  updated_at timestamptz not null default now()
);

create or replace function private.create_fruxa_profile()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (user_id, plan)
  values (new.id, 'free')
  on conflict (user_id) do nothing;
  return new;
end;
$$;

revoke all on function private.create_fruxa_profile() from public, anon, authenticated;

drop trigger if exists on_auth_user_created_fruxa_profile on auth.users;
create trigger on_auth_user_created_fruxa_profile
  after insert on auth.users
  for each row execute function private.create_fruxa_profile();

alter table public.profiles enable row level security;
alter table public.monthly_usage enable row level security;
alter table public.generation_jobs enable row level security;
alter table public.compute_budget enable row level security;

drop policy if exists "users_read_own_fruxa_profile" on public.profiles;
create policy "users_read_own_fruxa_profile"
  on public.profiles for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_usage" on public.monthly_usage;
create policy "users_read_own_fruxa_usage"
  on public.monthly_usage for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_jobs" on public.generation_jobs;
create policy "users_read_own_fruxa_jobs"
  on public.generation_jobs for select to authenticated
  using ((select auth.uid()) = user_id);

-- Clients may read only their own non-secret rows. All writes are server-side.
revoke all on public.profiles, public.monthly_usage, public.generation_jobs, public.compute_budget
  from anon, authenticated;
grant select on public.profiles, public.monthly_usage, public.generation_jobs to authenticated;
revoke all on public.compute_budget from anon, authenticated;

create or replace function public.reserve_fruxa_generation(
  p_user_id uuid,
  p_month_start date,
  p_audio_seconds integer,
  p_reserved_compute_usd numeric
)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_plan text;
  v_audio_limit integer;
  v_used_audio integer;
  v_free_used integer;
  v_reserved_audio integer;
  v_job_id uuid;
  v_budget public.compute_budget%rowtype;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_user_id is null or p_audio_seconds is null or p_audio_seconds <= 0
     or p_reserved_compute_usd is null or p_reserved_compute_usd <= 0 then
    raise exception 'invalid_reservation';
  end if;
  if p_month_start <> date_trunc('month', timezone('utc', now()))::date then
    raise exception 'invalid_usage_month';
  end if;

  select plan, free_seconds_used into v_plan, v_free_used
  from public.profiles
  where user_id = p_user_id
  for update;

  if not found then
    raise exception 'profile_not_found';
  end if;

  v_audio_limit := case v_plan
    when 'free' then 300
    when 'basic' then 3600
    when 'premium' then 8400
    else 0
  end;

  insert into public.monthly_usage (user_id, month_start)
  values (p_user_id, p_month_start)
  on conflict (user_id, month_start) do nothing;

  select generated_seconds into v_used_audio
  from public.monthly_usage
  where user_id = p_user_id and month_start = p_month_start
  for update;

  select coalesce(sum(reserved_audio_seconds), 0)::integer into v_reserved_audio
  from public.generation_jobs
  where user_id = p_user_id
    and month_start = p_month_start
    and status in ('reserved', 'queued', 'running');

  if v_plan = 'free' then
    if v_free_used + v_reserved_audio + p_audio_seconds > v_audio_limit then
      raise exception 'free_lifetime_audio_quota_exceeded';
    end if;
  elsif v_used_audio + v_reserved_audio + p_audio_seconds > v_audio_limit then
    raise exception 'monthly_audio_quota_exceeded';
  end if;

  insert into public.compute_budget (month_start)
  values (p_month_start)
  on conflict (month_start) do nothing;

  select * into v_budget
  from public.compute_budget
  where month_start = p_month_start
  for update;

  if v_budget.paused
     or v_budget.used_usd + v_budget.reserved_usd + p_reserved_compute_usd > v_budget.cap_usd then
    raise exception 'global_compute_budget_reached';
  end if;

  insert into public.generation_jobs (
    user_id, month_start, status, plan_at_reservation, reserved_audio_seconds, reserved_compute_usd
  ) values (
    p_user_id, p_month_start, 'reserved', v_plan, p_audio_seconds, p_reserved_compute_usd
  ) returning id into v_job_id;

  update public.compute_budget
  set reserved_usd = reserved_usd + p_reserved_compute_usd,
      updated_at = now()
  where month_start = p_month_start;

  return v_job_id;
end;
$$;

create or replace function public.settle_fruxa_generation(
  p_job_id uuid,
  p_success boolean,
  p_actual_audio_seconds integer,
  p_actual_compute_usd numeric,
  p_error_code text default null
)
returns text
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_job public.generation_jobs%rowtype;
  v_final_status text;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_actual_audio_seconds is null or p_actual_audio_seconds < 0
     or p_actual_compute_usd is null or p_actual_compute_usd < 0 then
    raise exception 'invalid_settlement';
  end if;

  select * into v_job
  from public.generation_jobs
  where id = p_job_id
  for update;

  if not found or v_job.status not in ('reserved', 'queued', 'running') then
    raise exception 'job_not_active';
  end if;

  v_final_status := case
    when p_success and p_actual_audio_seconds <= v_job.reserved_audio_seconds then 'succeeded'
    else 'failed'
  end;

  update public.compute_budget
  set reserved_usd = greatest(0, reserved_usd - v_job.reserved_compute_usd),
      used_usd = used_usd + p_actual_compute_usd,
      paused = paused or (used_usd + p_actual_compute_usd >= cap_usd),
      updated_at = now()
  where month_start = v_job.month_start;

  update public.generation_jobs
  set status = v_final_status,
      actual_audio_seconds = case when v_final_status = 'succeeded' then p_actual_audio_seconds else 0 end,
      actual_compute_usd = p_actual_compute_usd,
      error_code = case when v_final_status = 'succeeded' then null else coalesce(p_error_code, 'generation_failed_or_audio_reservation_exceeded') end,
      finished_at = now()
  where id = p_job_id;

  if v_final_status = 'succeeded' then
    if v_job.plan_at_reservation = 'free' then
      update public.profiles
      set free_seconds_used = free_seconds_used + p_actual_audio_seconds,
          updated_at = now()
      where user_id = v_job.user_id;
    else
      insert into public.monthly_usage (user_id, month_start, generated_seconds)
      values (v_job.user_id, v_job.month_start, p_actual_audio_seconds)
      on conflict (user_id, month_start)
      do update set generated_seconds = public.monthly_usage.generated_seconds + excluded.generated_seconds;
    end if;
  end if;

  return v_final_status;
end;
$$;

revoke all on function public.reserve_fruxa_generation(uuid, date, integer, numeric) from public, anon, authenticated;
revoke all on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) from public, anon, authenticated;
grant execute on function public.reserve_fruxa_generation(uuid, date, integer, numeric) to service_role;
grant execute on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) to service_role;

comment on table public.compute_budget is
  'Server-only monthly Modal compute ledger. Application pause at $25 is not a provider-side billing hard cap.';
 then
      raise exception 'device_id_required';
    end if;
    insert into public.device_free_usage (device_hash)
    values (p_device_hash) on conflict (device_hash) do nothing;
    select free_seconds_used into v_device_used
    from public.device_free_usage where device_hash = p_device_hash for update;
    select coalesce(sum(reserved_audio_seconds), 0)::integer into v_reserved_audio
    from public.generation_jobs
    where device_hash = p_device_hash and plan_at_reservation = 'free'
      and status in ('reserved', 'queued', 'running');
    if v_device_used + v_reserved_audio + p_audio_seconds > v_audio_limit then
      raise exception 'free_device_lifetime_audio_quota_exceeded';
    end if;
  elsif v_used_audio + v_reserved_audio + p_audio_seconds > v_audio_limit then
    raise exception 'monthly_audio_quota_exceeded';
  end if;

  insert into public.compute_budget (month_start)
  values (p_month_start)
  on conflict (month_start) do nothing;

  select * into v_budget
  from public.compute_budget
  where month_start = p_month_start
  for update;

  if v_budget.paused
     or v_budget.used_usd + v_budget.reserved_usd + p_reserved_compute_usd > v_budget.cap_usd then
    raise exception 'global_compute_budget_reached';
  end if;

  insert into public.generation_jobs (
    user_id, month_start, status, plan_at_reservation, reserved_audio_seconds, reserved_compute_usd
  ) values (
    p_user_id, p_month_start, 'reserved', v_plan, p_audio_seconds, p_reserved_compute_usd
  ) returning id into v_job_id;

  update public.compute_budget
  set reserved_usd = reserved_usd + p_reserved_compute_usd,
      updated_at = now()
  where month_start = p_month_start;

  return v_job_id;
end;
$$;

create or replace function public.settle_fruxa_generation(
  p_job_id uuid,
  p_success boolean,
  p_actual_audio_seconds integer,
  p_actual_compute_usd numeric,
  p_error_code text default null
)
returns text
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_job public.generation_jobs%rowtype;
  v_final_status text;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_actual_audio_seconds is null or p_actual_audio_seconds < 0
     or p_actual_compute_usd is null or p_actual_compute_usd < 0 then
    raise exception 'invalid_settlement';
  end if;

  select * into v_job
  from public.generation_jobs
  where id = p_job_id
  for update;

  if not found or v_job.status not in ('reserved', 'queued', 'running') then
    raise exception 'job_not_active';
  end if;

  v_final_status := case
    when p_success and p_actual_audio_seconds <= v_job.reserved_audio_seconds then 'succeeded'
    else 'failed'
  end;

  update public.compute_budget
  set reserved_usd = greatest(0, reserved_usd - v_job.reserved_compute_usd),
      used_usd = used_usd + p_actual_compute_usd,
      paused = paused or (used_usd + p_actual_compute_usd >= cap_usd),
      updated_at = now()
  where month_start = v_job.month_start;

  update public.generation_jobs
  set status = v_final_status,
      actual_audio_seconds = case when v_final_status = 'succeeded' then p_actual_audio_seconds else 0 end,
      actual_compute_usd = p_actual_compute_usd,
      error_code = case when v_final_status = 'succeeded' then null else coalesce(p_error_code, 'generation_failed_or_audio_reservation_exceeded') end,
      finished_at = now()
  where id = p_job_id;

  if v_final_status = 'succeeded' then
    if v_job.plan_at_reservation = 'free' then
      update public.profiles
      set free_seconds_used = free_seconds_used + p_actual_audio_seconds,
          updated_at = now()
      where user_id = v_job.user_id;
    else
      insert into public.monthly_usage (user_id, month_start, generated_seconds)
      values (v_job.user_id, v_job.month_start, p_actual_audio_seconds)
      on conflict (user_id, month_start)
      do update set generated_seconds = public.monthly_usage.generated_seconds + excluded.generated_seconds;
    end if;
  end if;

  return v_final_status;
end;
$$;

revoke all on function public.reserve_fruxa_generation(uuid, date, integer, numeric) from public, anon, authenticated;
revoke all on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) from public, anon, authenticated;
grant execute on function public.reserve_fruxa_generation(uuid, date, integer, numeric) to service_role;
grant execute on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) to service_role;

comment on table public.compute_budget is
  'Server-only monthly Modal compute ledger. Application pause at $25 is not a provider-side billing hard cap.';
),
  free_seconds_used integer not null default 0 check (free_seconds_used >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.device_free_usage enable row level security;
revoke all on public.device_free_usage from public, anon, authenticated;

create table if not exists public.compute_budget (
  month_start date primary key,
  cap_usd numeric(12,6) not null default 25.000000 check (cap_usd > 0),
  used_usd numeric(12,6) not null default 0 check (used_usd >= 0),
  reserved_usd numeric(12,6) not null default 0 check (reserved_usd >= 0),
  paused boolean not null default false,
  updated_at timestamptz not null default now()
);

create or replace function private.create_fruxa_profile()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (user_id, plan)
  values (new.id, 'free')
  on conflict (user_id) do nothing;
  return new;
end;
$$;

revoke all on function private.create_fruxa_profile() from public, anon, authenticated;

drop trigger if exists on_auth_user_created_fruxa_profile on auth.users;
create trigger on_auth_user_created_fruxa_profile
  after insert on auth.users
  for each row execute function private.create_fruxa_profile();

alter table public.profiles enable row level security;
alter table public.monthly_usage enable row level security;
alter table public.generation_jobs enable row level security;
alter table public.compute_budget enable row level security;

drop policy if exists "users_read_own_fruxa_profile" on public.profiles;
create policy "users_read_own_fruxa_profile"
  on public.profiles for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_usage" on public.monthly_usage;
create policy "users_read_own_fruxa_usage"
  on public.monthly_usage for select to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "users_read_own_fruxa_jobs" on public.generation_jobs;
create policy "users_read_own_fruxa_jobs"
  on public.generation_jobs for select to authenticated
  using ((select auth.uid()) = user_id);

-- Clients may read only their own non-secret rows. All writes are server-side.
revoke all on public.profiles, public.monthly_usage, public.generation_jobs, public.compute_budget
  from anon, authenticated;
grant select on public.profiles, public.monthly_usage, public.generation_jobs to authenticated;
revoke all on public.compute_budget from anon, authenticated;

create or replace function public.reserve_fruxa_generation(
  p_user_id uuid,
  p_month_start date,
  p_audio_seconds integer,
  p_reserved_compute_usd numeric
)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_plan text;
  v_audio_limit integer;
  v_used_audio integer;
  v_free_used integer;
  v_reserved_audio integer;
  v_job_id uuid;
  v_budget public.compute_budget%rowtype;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_user_id is null or p_audio_seconds is null or p_audio_seconds <= 0
     or p_reserved_compute_usd is null or p_reserved_compute_usd <= 0 then
    raise exception 'invalid_reservation';
  end if;
  if p_month_start <> date_trunc('month', timezone('utc', now()))::date then
    raise exception 'invalid_usage_month';
  end if;

  select plan, free_seconds_used into v_plan, v_free_used
  from public.profiles
  where user_id = p_user_id
  for update;

  if not found then
    raise exception 'profile_not_found';
  end if;

  v_audio_limit := case v_plan
    when 'free' then 300
    when 'basic' then 3600
    when 'premium' then 8400
    else 0
  end;

  insert into public.monthly_usage (user_id, month_start)
  values (p_user_id, p_month_start)
  on conflict (user_id, month_start) do nothing;

  select generated_seconds into v_used_audio
  from public.monthly_usage
  where user_id = p_user_id and month_start = p_month_start
  for update;

  select coalesce(sum(reserved_audio_seconds), 0)::integer into v_reserved_audio
  from public.generation_jobs
  where user_id = p_user_id
    and month_start = p_month_start
    and status in ('reserved', 'queued', 'running');

  if v_plan = 'free' then
    if v_free_used + v_reserved_audio + p_audio_seconds > v_audio_limit then
      raise exception 'free_lifetime_audio_quota_exceeded';
    end if;
  elsif v_used_audio + v_reserved_audio + p_audio_seconds > v_audio_limit then
    raise exception 'monthly_audio_quota_exceeded';
  end if;

  insert into public.compute_budget (month_start)
  values (p_month_start)
  on conflict (month_start) do nothing;

  select * into v_budget
  from public.compute_budget
  where month_start = p_month_start
  for update;

  if v_budget.paused
     or v_budget.used_usd + v_budget.reserved_usd + p_reserved_compute_usd > v_budget.cap_usd then
    raise exception 'global_compute_budget_reached';
  end if;

  insert into public.generation_jobs (
    user_id, month_start, status, plan_at_reservation, reserved_audio_seconds, reserved_compute_usd
  ) values (
    p_user_id, p_month_start, 'reserved', v_plan, p_audio_seconds, p_reserved_compute_usd
  ) returning id into v_job_id;

  update public.compute_budget
  set reserved_usd = reserved_usd + p_reserved_compute_usd,
      updated_at = now()
  where month_start = p_month_start;

  return v_job_id;
end;
$$;

create or replace function public.settle_fruxa_generation(
  p_job_id uuid,
  p_success boolean,
  p_actual_audio_seconds integer,
  p_actual_compute_usd numeric,
  p_error_code text default null
)
returns text
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_job public.generation_jobs%rowtype;
  v_final_status text;
begin
  if current_user <> 'service_role' then
    raise exception 'service_role_required' using errcode = '42501';
  end if;
  if p_actual_audio_seconds is null or p_actual_audio_seconds < 0
     or p_actual_compute_usd is null or p_actual_compute_usd < 0 then
    raise exception 'invalid_settlement';
  end if;

  select * into v_job
  from public.generation_jobs
  where id = p_job_id
  for update;

  if not found or v_job.status not in ('reserved', 'queued', 'running') then
    raise exception 'job_not_active';
  end if;

  v_final_status := case
    when p_success and p_actual_audio_seconds <= v_job.reserved_audio_seconds then 'succeeded'
    else 'failed'
  end;

  update public.compute_budget
  set reserved_usd = greatest(0, reserved_usd - v_job.reserved_compute_usd),
      used_usd = used_usd + p_actual_compute_usd,
      paused = paused or (used_usd + p_actual_compute_usd >= cap_usd),
      updated_at = now()
  where month_start = v_job.month_start;

  update public.generation_jobs
  set status = v_final_status,
      actual_audio_seconds = case when v_final_status = 'succeeded' then p_actual_audio_seconds else 0 end,
      actual_compute_usd = p_actual_compute_usd,
      error_code = case when v_final_status = 'succeeded' then null else coalesce(p_error_code, 'generation_failed_or_audio_reservation_exceeded') end,
      finished_at = now()
  where id = p_job_id;

  if v_final_status = 'succeeded' then
    if v_job.plan_at_reservation = 'free' then
      update public.profiles
      set free_seconds_used = free_seconds_used + p_actual_audio_seconds,
          updated_at = now()
      where user_id = v_job.user_id;
    else
      insert into public.monthly_usage (user_id, month_start, generated_seconds)
      values (v_job.user_id, v_job.month_start, p_actual_audio_seconds)
      on conflict (user_id, month_start)
      do update set generated_seconds = public.monthly_usage.generated_seconds + excluded.generated_seconds;
    end if;
  end if;

  return v_final_status;
end;
$$;

revoke all on function public.reserve_fruxa_generation(uuid, date, integer, numeric) from public, anon, authenticated;
revoke all on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) from public, anon, authenticated;
grant execute on function public.reserve_fruxa_generation(uuid, date, integer, numeric) to service_role;
grant execute on function public.settle_fruxa_generation(uuid, boolean, integer, numeric, text) to service_role;

comment on table public.compute_budget is
  'Server-only monthly Modal compute ledger. Application pause at $25 is not a provider-side billing hard cap.';
