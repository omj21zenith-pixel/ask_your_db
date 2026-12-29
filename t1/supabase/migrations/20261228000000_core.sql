-- Core schema, roles, permission functions, RLS policies and grants.
-- Roles are created without passwords or login; see README.md for setting them.

create schema business;
create schema app;
create schema authz;

create role ai_reader nologin;
create role app_server nologin;
create role admin_service nologin;

-- Application data -------------------------------------------------
create table app.profiles (
  id uuid primary key references auth.users(id) on delete restrict,
  email text not null unique,
  display_name text not null,
  role text not null default 'user' check (role in ('user', 'admin')),
  status text not null default 'active'
    check (status in ('active', 'inactive', 'deleted')),
  is_demo boolean not null default false,
  last_seen_at timestamptz,
  privacy_ack_at timestamptz,
  created_at timestamptz not null default now()
);

create table app.groups (
  id bigint generated always as identity primary key,
  name text not null unique
);

create table app.user_groups (
  user_id uuid not null references app.profiles(id),
  group_id bigint not null references app.groups(id) on delete cascade,
  primary key (user_id, group_id)
);

create table app.chats (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references app.profiles(id),
  title text not null,
  hidden_by_user_at timestamptz,
  created_at timestamptz not null default now()
);

create table app.messages (
  id bigint generated always as identity primary key,
  chat_id uuid not null references app.chats(id),
  sender text not null check (sender in ('user', 'assistant')),
  content text not null,
  sql_text text,
  result_json jsonb,
  feedback smallint check (feedback in (-1, 1)),
  created_at timestamptz not null default now()
);

create table app.glossary (
  id bigint generated always as identity primary key,
  term text not null unique,
  definition text not null,
  updated_by uuid references app.profiles(id),
  updated_at timestamptz not null default now()
);

create table app.audit_log (
  id bigint generated always as identity primary key,
  run_id uuid unique,
  actor_id uuid not null references app.profiles(id),
  effective_user_id uuid references app.profiles(id),
  action text not null,
  status text not null check (status in ('success', 'rejected', 'error')),
  question text,
  sql_text text,
  tables_used text[],
  row_count integer,
  duration_ms integer,
  input_tokens integer,
  output_tokens integer,
  step_count integer,
  retry_count integer,
  model text,
  error_code text check (error_code in ('guard_rejected', 'sql_error',
    'timeout', 'rate_limited', 'model_unavailable', 'step_limit',
    'daily_limit', 'audit_failed', 'internal')),
  error text,
  details jsonb not null default '{}',
  created_at timestamptz not null default now()
);

create table app.agent_steps (
  id bigint generated always as identity primary key,
  run_id uuid not null references app.audit_log(run_id),
  step_no integer not null,
  kind text not null check (kind in ('model_call', 'tool_call', 'retry',
    'guard_rejection', 'error')),
  tool_name text,
  sql_text text,
  status text not null check (status in ('success', 'rejected', 'error')),
  error_code text check (error_code in ('guard_rejected', 'sql_error',
    'timeout', 'rate_limited', 'model_unavailable', 'step_limit',
    'daily_limit', 'audit_failed', 'internal')),
  error text,
  row_count integer,
  duration_ms integer,
  input_tokens integer,
  output_tokens integer,
  started_at timestamptz not null,
  unique (run_id, step_no)
);

-- Business data ----------------------------------------------------
create table business.regions (
  id bigint generated always as identity primary key,
  name text not null unique
);

create table business.products (
  id bigint generated always as identity primary key,
  name text not null,
  category text not null,
  unit_price numeric(12,2) not null check (unit_price >= 0)
);

create table business.customers (
  id bigint generated always as identity primary key,
  name text not null,
  region_id bigint not null references business.regions(id)
);

create table business.orders (
  id bigint generated always as identity primary key,
  customer_id bigint not null references business.customers(id),
  region_id bigint not null references business.regions(id),
  status text not null check (status in ('completed', 'refunded', 'cancelled')),
  ordered_at timestamptz not null
);

create table business.order_items (
  id bigint generated always as identity primary key,
  order_id bigint not null references business.orders(id) on delete cascade,
  product_id bigint not null references business.products(id),
  quantity integer not null check (quantity > 0),
  unit_price numeric(12,2) not null check (unit_price >= 0)
);

create table business.rls_demo (
  id bigint generated always as identity primary key,
  region_id bigint not null references business.regions(id),
  note text not null
);

create table app.group_regions (
  group_id bigint not null references app.groups(id) on delete cascade,
  region_id bigint not null references business.regions(id) on delete cascade,
  primary key (group_id, region_id)
);

create index on app.user_groups (group_id);
create index on app.group_regions (region_id);
create index on app.chats (user_id, created_at desc);
create index on app.messages (chat_id, id);
create index on app.audit_log (actor_id, created_at desc);
create index on app.audit_log (created_at desc);
create index on app.audit_log (error_code, created_at desc);
create index on business.customers (region_id);
create index on business.orders (region_id, ordered_at);
create index on business.orders (customer_id);
create index on business.order_items (order_id);
create index on business.order_items (product_id);

-- Permission functions ---------------------------------------------
create function authz.current_user_id() returns uuid
language sql stable set search_path = ''
as $$ select nullif(current_setting('app.user_id', true), '')::uuid $$;

create function authz.is_active() returns boolean
language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from app.profiles
    where id = authz.current_user_id() and status = 'active'
  )
$$;

create function authz.allowed_region_ids() returns setof bigint
language sql stable security definer set search_path = ''
as $$
  select distinct gr.region_id
  from app.user_groups ug
  join app.group_regions gr on gr.group_id = ug.group_id
  join app.profiles p on p.id = ug.user_id
  where ug.user_id = authz.current_user_id() and p.status = 'active'
$$;

create function authz.set_demo_rls(enabled boolean) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  if enabled is null then
    raise exception 'enabled must be true or false';
  elsif enabled then
    alter table business.rls_demo enable row level security;
  else
    alter table business.rls_demo disable row level security;
  end if;
end
$$;

create function authz.health_snapshot() returns jsonb
language sql security definer set search_path = ''
as $$
  select jsonb_build_object(
    'connections', (select count(*) from pg_catalog.pg_stat_activity
                    where datname = current_database()),
    'long_queries', (select count(*) from pg_catalog.pg_stat_activity
                     where datname = current_database() and state = 'active'
                       and now() - query_start > interval '5 seconds'),
    'database_bytes', pg_catalog.pg_database_size(current_database()),
    'cache_hit_rate', (select round(blks_hit::numeric
                         / nullif(blks_hit + blks_read, 0), 4)
                       from pg_catalog.pg_stat_database
                       where datname = current_database())
  )
$$;

revoke execute on all functions in schema authz from public;
grant usage on schema authz to ai_reader, admin_service;
grant execute on function authz.current_user_id(), authz.is_active(),
  authz.allowed_region_ids() to ai_reader;
grant execute on function authz.set_demo_rls(boolean),
  authz.health_snapshot() to admin_service;

-- RLS on every table -----------------------------------------------
do $$
declare t record;
begin
  for t in select schemaname, tablename from pg_tables
           where schemaname in ('app', 'business')
  loop
    execute format('alter table %I.%I enable row level security',
                   t.schemaname, t.tablename);
    execute format('create policy admin_service_all on %I.%I
                    to admin_service using (true) with check (true)',
                   t.schemaname, t.tablename);
    if t.schemaname = 'app' then
      execute format('create policy app_server_all on %I.%I
                      to app_server using (true) with check (true)',
                     t.schemaname, t.tablename);
    end if;
  end loop;
end
$$;

create policy ai_read on business.products for select to ai_reader
  using ((select authz.is_active()));
create policy ai_read on business.regions for select to ai_reader
  using (id in (select authz.allowed_region_ids()));
create policy ai_read on business.customers for select to ai_reader
  using (region_id in (select authz.allowed_region_ids()));
create policy ai_read on business.orders for select to ai_reader
  using (region_id in (select authz.allowed_region_ids()));
create policy ai_read on business.order_items for select to ai_reader
  using (order_id in (select o.id from business.orders o));
create policy ai_read on business.rls_demo for select to ai_reader
  using (region_id in (select authz.allowed_region_ids()));

-- Grants -----------------------------------------------------------
grant usage on schema business to ai_reader, admin_service;
grant select on all tables in schema business to ai_reader;
grant select, insert, update, delete on all tables in schema business
  to admin_service;

grant usage on schema app to app_server, admin_service;
grant select on all tables in schema app to app_server, admin_service;
grant insert on app.chats, app.messages, app.audit_log, app.agent_steps
  to app_server;
grant update (title, hidden_by_user_at) on app.chats to app_server;
grant update (feedback) on app.messages to app_server;
grant update (last_seen_at, privacy_ack_at) on app.profiles to app_server;
grant insert, update on app.profiles to admin_service;
grant insert, update, delete on app.groups, app.user_groups,
  app.group_regions, app.glossary to admin_service;
grant insert on app.audit_log to admin_service;

alter role ai_reader set statement_timeout = '10s';
alter role ai_reader set default_transaction_read_only = on;
