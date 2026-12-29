# Ask Your Database: Build Specification

**For Claude Code.** Read this whole file before writing code.

- Build the tickets in section 6 in order, one at a time. After each, run its tests, show the results, commit, and stop for review.
- A human does section 8 (Supabase setup): steps 1–3 and 6 **before** the Ticket 1 migration is applied to the hosted project, steps 4, 5 and 7 after it, and steps 8–9 once Ticket 2 works.
- The constraints in section 5 override convenience. If one blocks you, stop and ask; do not weaken it.
- Check current official docs for LangChain, `langchain-google-genai`, `supabase-py` and Streamlit before using their APIs. Pin the versions you choose.
- Never print, log or commit secrets.

---

## 1. Product description

Ask Your Database lets people query a Postgres database in plain English. A user asks "What were total sales last month?" and an AI agent inspects the schema, writes SQL, runs it, corrects its own errors, and returns a short summary, a result table and the SQL it used.

Each user sees only the rows they are allowed to see. Postgres Row Level Security (RLS) enforces this, not the AI model. Admins manage users, access, data, logs and database health from a separate dashboard. They can also watch what the agent is doing and diagnose why it was slow, wrong or failed.

**Sample domain:** an online shop with sales regions. Users belong to groups, and groups grant access to regions.

**Signature demo:** two users ask "What were total sales?" and get different, correct answers. The admin then sees both queries in the activity log.

**Not in v1:** agent writes to the database, user-uploaded databases, multiple organizations, a mobile app, scheduled reports.

---

## 2. Features

### End user
| Feature | Behavior |
|---|---|
| Login | Email and password through Supabase Auth; password reset by emailed code |
| My access | Shows the user's groups, regions and available tables |
| Chat | Plain-English questions, with follow-ups in the same chat |
| Results | Summary, table, simple chart when useful, expandable "Show SQL" |
| Clarification | The agent asks a question when a request is ambiguous |
| Download | CSV, with the same row cap as the displayed result |
| Saved chats | List, reopen and continue past chats |
| Remove from my view | Hides a chat from the user. The UI states that admins can still see it |
| Feedback | Thumbs up or down on each answer |

### Admin (also has every end-user feature)
| Feature | Behavior |
|---|---|
| Users | Invite, deactivate, reactivate, delete |
| Delete user | Soft delete: blocks login and hides the user from the default list; chats and logs remain |
| Access | Add users to groups; grant or revoke regions per group |
| Mock users | Create pre-confirmed demo users marked `is_demo`; one-click demo reset |
| View as user | Run a question with another user's permissions. Logs record both people |
| Data CRUD | Forms for business tables. Never through chat |
| RLS status | Read-only list of tables with RLS state and policies |
| RLS demo toggle | Turns RLS on or off for `business.rls_demo` only, with confirmation and logging |
| Active users | Users seen in the last 5 minutes |
| Activity logs | Filter by user, date and status; view question, SQL, tables, rows, duration, tokens, error |
| Agent monitor | Feed of recent agent runs, refreshed every 20 seconds while open: user, question, status, error code, steps, retries, duration, tokens. Opening a run shows its step timeline: each model call, tool call, SQL attempt, guard rejection, retry and error, in order, with timing |
| Agent diagnostics | For a chosen period, filterable by user and error code: success, rejected and error rates; p50 and p95 duration; average steps and retries per question; top error codes and guard rejection reasons; SQL self-correction rate; Gemini rate-limit hits; token use per day and per user; slowest runs; thumbs-down rate, with links to the runs behind each figure |
| All chats | Read every chat, including hidden ones |
| Glossary | Edit business definitions the agent uses |
| Health | Connections, long-running queries, database size and cache hit rate, refreshed every 20 seconds while open |

---

## 3. Roles

### Application roles
Stored in `app.profiles.role`, which is the only source of truth. Never read a role from user-editable metadata.

| Capability | End user | Admin |
|---|---|---|
| Ask questions within own access | Yes | Yes |
| View, hide and download own chats and results | Yes | Yes |
| View all chats, logs and agent traces | No | Yes |
| Manage users, groups, regions, glossary | No | Yes |
| Business data CRUD | No | Yes, forms only |
| View as another user | No | Yes, logged |

There is no shared admin password. Admins are normal accounts with `role = 'admin'`. An admin cannot deactivate, delete or demote themselves, and the last active admin cannot be removed. Admins need a group like anyone else for chat to return regional data; the seed gives them one that covers every region.

### Database roles
| Role | Used by | Can do |
|---|---|---|
| `ai_reader` | Agent's `run_query` tool only | `SELECT` on `business` tables, filtered by RLS |
| `app_server` | Login checks, chats, logs, glossary reads | Read `app`; write chats; insert logs. No access to `business` |
| `admin_service` | Admin service only | Manage `app` access data and CRUD on `business` |
| `postgres` | Migrations only | Never used by the running app |

---

## 4. Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.12 |
| UI | Streamlit (multipage) |
| Agent | LangChain `create_agent` |
| Model | Gemini API through `langchain-google-genai`; model name from `GEMINI_MODEL` |
| Database | Supabase Postgres |
| Auth | Supabase Auth, email and password, through `supabase-py` |
| Database driver | `psycopg` 3 with `psycopg_pool` |
| SQL parsing | `sqlglot` |
| Settings | `pydantic-settings` |
| Tests and lint | `pytest`, `ruff` |
| Migrations | Supabase CLI |
| Version control and CI | Git, GitHub Actions |
| Hosting | Streamlit Community Cloud |

### Architecture

```text
End user / Admin browser
          |
          v
Streamlit server: auth guard -> router
          |                        |
          v                        v
   LangChain agent           Admin service
   (Gemini API)              (re-checks admin role)
          |                        |
          v                        |
      SQL guard                    |
          | ai_reader              | admin_service + Supabase secret key
          | + verified user ID     |
          v                        v
Supabase: Auth | business (RLS) | app | authz functions
```

### Repository layout

```text
.
├── app.py                     # entry point, login, role-based navigation
├── pages_user/                # chat.py, my_access.py
├── pages_admin/               # users.py, access.py, data.py, logs.py,
│                              # chats.py, glossary.py, rls.py, health.py,
│                              # agent_monitor.py, diagnostics.py
├── src/askdb/
│   ├── config.py              # typed settings
│   ├── telemetry.py           # in-memory step trace, error codes, redaction
│   ├── auth.py                # login, OTP, require_user, require_admin
│   ├── db.py                  # three separate connection pools
│   ├── sql_guard.py           # validation and safe rendering
│   ├── query.py               # runs guarded SQL as ai_reader
│   ├── agent.py               # agent, tools, prompt
│   ├── chats.py  audit.py  export.py
│   └── admin/                 # users.py, access.py, data.py, health.py,
│                              # diagnostics.py
├── supabase/migrations/       # schema, roles, policies
├── scripts/                   # seed.py, bootstrap_admin.py, run_evals.py
├── evals/questions.yaml
├── tests/
├── .streamlit/secrets.toml.example
├── .env.example  .gitignore  requirements.txt  README.md
└── .github/workflows/ci.yml
```

### Settings

| Name | Purpose |
|---|---|
| `SUPABASE_URL` | Project URL |
| `SUPABASE_PUBLISHABLE_KEY` | User login (older projects: `anon` key) |
| `SUPABASE_SECRET_KEY` | Creating and blocking users; admin service only (older projects: `service_role` key) |
| `DB_URL_AI_READER`, `DB_URL_APP_SERVER`, `DB_URL_ADMIN_SERVICE` | One connection string per database role |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Model access |
| `MAX_ROWS` = 200 | Result cap |
| `QUERY_TIMEOUT_MS` = 10000 | Query time limit |
| `MAX_AGENT_STEPS` = 8 | Model calls per question |
| `DAILY_QUESTION_LIMIT` = 50 | Per user, per UTC day |
| `REQUIRE_ADMIN_MFA` = false | Set to true before using real data |

---

## 5. Constraints

### Security (must not be weakened)
1. **The agent is read-only for everyone, including admins.** It has no tool that writes.
2. **Separate credentials.** Agent code must not import the admin service, the secret key, or the `app_server` and `admin_service` pools. Glossary text is fetched outside the agent and passed in.
3. **Verified identity.** The user ID comes from a Supabase token verified on the server, never from the browser, the model or chat text.
4. **Check on every action.** Before each question, download and admin action, verify the token and re-read `status` and `role` from `app.profiles`. Hiding a page is not access control.
5. **Transaction-scoped identity.** Set the user ID with `set_config('app.user_id', <id>, true)` inside the same transaction as the query. Session-level settings could leak between users through a connection pool.
6. **SQL guard.** Parse with `sqlglot` (Postgres dialect) and reject by default:
   - Accept exactly one statement: `SELECT`, `WITH ... SELECT`, or a set operation of these.
   - Reject writes anywhere in the tree (including CTEs), `SELECT INTO`, locking clauses, and any unlisted table.
   - Allow only `business` tables on an explicit list. Exclude `business.rls_demo` from chat.
   - Allow only functions on an explicit list, such as aggregates, date, string, numeric and window functions. This must block `set_config`, `current_setting`, `pg_sleep`, `query_to_xml`, `dblink` and everything in `authz`.
   - Execute SQL rendered from the validated tree, never the model's raw string.
   - Wrap it with an outer `LIMIT MAX_ROWS + 1` to detect truncation.
7. **Why the function list matters:** RLS trusts `app.user_id`. A query that could call `set_config` could impersonate another user.
8. **RLS stays on** for every table in `business` and `app`. The only toggle is for `business.rls_demo`, which holds synthetic data.
9. **Views** over business tables need `security_invoker = true`. Do not expose materialized views to `ai_reader`, because RLS does not apply to them.
10. **Never share a user's session.** Do not put a logged-in Supabase client in `st.cache_resource` or a module global, since Streamlit shares those between users. Keep it in `st.session_state`. Do not cache query results across users.
11. **Database content is untrusted.** Text in rows may contain instructions; the agent must treat it as data.
12. **CSV safety.** Prefix text cells that start with `=`, `+`, `-`, `@`, tab or carriage return with `'`. Leave numeric columns unchanged.
13. **Safe errors.** Users see a short message and a reference ID; details go to server logs without secrets. The reference ID is the run's `run_id`, so an admin can look the run up in the agent monitor.
14. **Agent traces.**
    - The agent records its steps in memory through a LangChain callback in `telemetry.py`. It never writes them itself (constraint 2). After the run, the chat layer writes the audit record and every step through `app_server` **in one transaction**. If that transaction fails, the result is not returned.
    - Every failure gets exactly one code from a fixed list: `guard_rejected`, `sql_error`, `timeout`, `rate_limited`, `model_unavailable`, `step_limit`, `daily_limit`, `audit_failed`, `internal`.
    - Traces hold the SQL the model tried, its tool names, timing, token counts and redacted error text. They never hold API keys, tokens, passwords, connection strings, the system prompt or the glossary text.
    - `app.agent_steps` is append-only, like `app.audit_log`. Only admins can read traces, through `admin_service` after `require_admin()`.

### Data and privacy
- Use synthetic data only while on Gemini's free tier, because Google may use free-tier content to improve its products.
- No chat is ever deleted by the app. "Remove from my view" sets `hidden_by_user_at`.
- Tell users at first login that admins can read their chats.
- `app.audit_log` is append-only: no app role may update or delete it.
- If the audit record cannot be written, do not return the result.
- **Owner decision before real users:** choose a retention period and a process for privacy deletion requests. Keeping everything forever may not be lawful everywhere.

### Platform
- Supabase's built-in email reaches only the project's team members and is limited to 2 emails an hour. Real users need custom SMTP.
- Supabase may pause free projects after about a week of low activity, and limits them to 500 MB each.
- Use the Supabase **session pooler**; the direct connection uses IPv6 by default. Keep each pool small (maximum 3 connections).
- Streamlit cannot read tokens after `#` in a URL, so invitation and reset emails must send a **code**, not rely on a link.
- Refreshing the browser logs the user out in v1. This is accepted.
- LangChain's default step limit is very high. Set both a model-call limit and a recursion limit explicitly.

---

## 6. Build plan: five tickets

### Ticket 1: Foundation, schema and RLS
**Goal:** a database that enforces per-user access before any AI exists.

**Tasks**
1. Create the repository layout, settings, pinned requirements, `.gitignore`, `ruff`, `pytest` and CI.
2. Create the first migration from the SQL below. Do not put passwords in migrations.
3. Add three separate connection pools in `db.py`.
4. Write `scripts/seed.py` (repeatable, fixed random seed): 4 regions, 20 products, 100 customers, about 2,000 orders across 18 months, and groups North, South and All Regions.
5. Write `scripts/bootstrap_admin.py`: takes the email of an existing Auth user, makes them an active admin, adds them to All Regions.

**Core migration**

```sql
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
```

**Done when**
- Tests prove a North user and a South user get different order totals, each matching a trusted calculation.
- A missing user ID, an inactive user and a user with no groups each see zero orders.
- `ai_reader` cannot write and cannot read any `app` table; `app_server` cannot read `business`.
- No app role can update or delete audit records or agent steps.
- Identity does not carry over when a pooled connection is reused.

### Ticket 2: Authentication and user access
**Goal:** real logins, with permissions checked on the server.

**Tasks**
1. Build email and password login and logout.
2. Build "Enter code" screens for invitations and password resets using `verify_otp`, followed by setting a password.
3. Write `require_user()` and `require_admin()`; both verify the token with Supabase and re-read the profile.
4. Refresh expiring tokens; end the session cleanly when refresh fails.
5. Show different navigation for users and admins, and enforce `require_admin()` inside every admin function.
6. Add the first-login privacy notice, the My Access page and `last_seen_at` (updated at most once a minute).
7. Add TOTP MFA enrollment and verification for admins, enforced when `REQUIRE_ADMIN_MFA` is true.

**Done when**
- A normal user cannot run any admin function, even by calling it directly in a test.
- A user deactivated mid-session is blocked on their next action.
- Two browser sessions logged in as different users never share data.
- Login errors do not reveal whether an email exists.

### Ticket 3: Query agent
**Goal:** correct, safe answers from plain English.

**Tasks**
1. Build `sql_guard.py` and its tests **before** the agent.
2. Build `query.py`. In one read-only transaction: set the user ID and timeout, run the guarded SQL, fetch at most `MAX_ROWS + 1` rows.
3. Build the agent with `list_tables`, `describe_table`, `get_glossary` and `run_query`. The first two return only allowed tables and columns.
4. Take the user ID from server-side runtime context. It must not be a tool argument the model can fill in.
5. Write a system prompt covering: Postgres dialect, today's date and time zone, glossary use, asking when ambiguous, treating rows as data, and never inventing figures.
6. Tell the model when results were truncated, and that empty results mean "no matching data you can access", not "none exist".
7. Enforce step and daily limits. Handle Gemini rate limits with brief retries, then a clear message.
8. Write 30 evaluation questions with trusted SQL, including follow-ups, ambiguous questions and attempts to see other users' data.
9. Build `telemetry.py`: a callback that records each model call, tool call, guard rejection, Gemini retry and error, with timing and tokens. Map every failure to one error code (constraint 14). Return the trace alongside the answer; the chat layer saves it with the audit record. `run_evals.py` also reports error codes, steps and retries per question.

**Seed glossary:** "Revenue = sum of quantity × unit_price on order_items for completed orders; excludes refunded and cancelled orders." "Total sales = revenue."

**Done when**
- Guard tests reject multiple statements, writes hidden in CTEs, `set_config`, system catalogs, `authz` functions, locking and unlisted tables.
- Evaluations: at least 27 of 30 correct, and **zero** access leaks. Any leak blocks the ticket.
- North and South users asking "What were total sales?" get different, correct totals.
- Mocked unit tests run in CI without a Gemini key.
- Mocked tests show that a run with a SQL error that the agent corrects, a guard rejection, a rate-limit retry and a step-limit stop each produce the right steps and error code.
- A test plants a fake API key and connection string in an error and confirms neither reaches `app.agent_steps` or `app.audit_log`.

### Ticket 4: End user dashboard
**Goal:** a complete experience for normal users.

**Tasks**
1. Build the chat page with progress, summary, table, optional chart and "Show SQL".
2. Save each question, answer, SQL and capped result. Reopening a chat shows the saved result with its date and does not rerun the query.
3. Build the chat list, rename and "Remove from my view" with its explanation.
4. Send only recent messages to the model as follow-up context.
5. Add CSV download, feedback and logging for each question and download.
6. Handle empty, truncated, rejected, timeout, quota and model-unavailable states.

**Done when**
- A chat survives logout and login.
- A user cannot open another user's chat by changing its ID.
- A hidden chat disappears for the user and remains visible to admins.
- CSV files match the displayed table and neutralize formulas.

### Ticket 5: Admin dashboard, hardening and release
**Goal:** full administration and a deployable product.

**Tasks**
1. Users: invite, deactivate, reactivate and soft delete. Block or restore the account in Supabase Auth as well. If one of the two steps fails, leave the user blocked and show a retry option.
2. Mock users: create with a confirmed email and a random password shown once; reset affects `is_demo` accounts only.
3. Groups, region access, glossary and business data forms. Use parameterized SQL and confirm deletes.
4. Logs and all-chats viewers with filters and pagination.
5. View as user: run through `ai_reader` with the chosen user's ID, show a permanent banner, and log both `actor_id` and `effective_user_id`.
6. RLS status, the demo toggle, active users and health panels.
7. Log every admin change with before and after values, never passwords or keys.
8. Agent monitor: a recent-runs feed with filters and pagination, and a run detail page showing the step timeline, linked from activity logs, chats and the user's reference ID.
9. Agent diagnostics: the metrics in section 2, computed in SQL by `admin/diagnostics.py`, with each figure linking to its runs. Admins can re-run a failed question through View as user; the re-run is read-only and logged as a new run.
10. Write the README with setup, screenshots and a demo script. Run the whole test suite, evaluations and a secret scan, then follow section 7.

**Done when**
- Every admin function has an "ordinary user is denied" test.
- The last active admin cannot be removed.
- Revoking a region changes the user's next answer.
- The demo toggle cannot affect any other table.
- A user's reference ID opens the matching run in the agent monitor, with every step shown.
- Diagnostics figures match hand-computed values on a seeded set of runs.
- The signature demo works from start to finish on the deployed app.

---

## 7. Deployment

**Before deploying:** all tests pass, no secrets exist in Git history, and the evaluations show zero leaks.

1. Push the repository to GitHub. Protect `main` and require CI to pass.
2. Complete section 8, steps 1–3 and 6, for the hosted Supabase project.
3. Apply migrations from the repository:
   ```bash
   supabase login
   supabase link --project-ref <PROJECT_REF>
   supabase db push --dry-run
   supabase db push
   ```
4. Set the database role passwords and build the connection strings (section 8, steps 4–5).
5. Run the seed script, then create the first admin (section 8, step 7). These scripts use a temporary `DB_URL_MIGRATIONS` variable set only in your terminal. Never add it to the hosted app.
6. In Streamlit Community Cloud, create an app from the repository: branch `main`, file `app.py`, Python 3.12.
7. Paste the settings from section 4 into the app's **Secrets**. Do not commit them.
8. Set the deployed URL as the Site URL in Supabase Auth.
9. Smoke test: log in as admin and as two mock users; ask "What were total sales?"; download a CSV; hide a chat; deactivate one user and confirm they are blocked; check the logs.
10. Before real data: turn on admin MFA, use Gemini's paid tier, configure custom SMTP, set up backups and agree the retention policy.

**Rollback:** redeploy the last good commit. Fix database problems with a new forward migration; do not edit one that has been applied.

---

## 8. Supabase and auth setup

A human does these steps. Dashboard labels may change slightly.

1. **Create the project.** At supabase.com, create a project near your users. Save the database password in a password manager.
2. **Collect the values.** Copy the project URL, project reference, publishable key and secret key. Never put the secret key in the browser or Git.
3. **Protect the schemas.** In the Data API settings, make sure `app`, `business` and `authz` are **not** exposed. The app connects to them directly.
4. **Set database passwords.** After the Ticket 1 migration is applied, run this in the SQL Editor with three different long random passwords. Do not save the query:
   ```sql
   alter role ai_reader with login password '<PASSWORD_1>';
   alter role app_server with login password '<PASSWORD_2>';
   alter role admin_service with login password '<PASSWORD_3>';
   ```
5. **Build the connection strings.** Click **Connect**, choose the **session pooler**, and replace the username and password for each role. URL-encode special characters:
   ```text
   postgresql://ai_reader.<PROJECT_REF>:<PASSWORD_1>@<POOLER_HOST>:5432/postgres?sslmode=require
   ```
6. **Configure email auth.**
   - Enable the Email provider and keep email confirmation on.
   - Turn **off** public sign-ups. Admins invite users.
   - Require passwords of at least 12 characters.
   - Set the Site URL to `http://localhost:8501` for development, then to the deployed URL.
   - In the **Invite user** and **Reset password** templates, show the code `{{ .Token }}` and tell people to enter it in the app.
   - Configure custom SMTP before inviting anyone outside your Supabase team. Until then, use mock users.
7. **Create the first admin.** Under Authentication > Users, add a user with your email and a strong password, and mark it confirmed. Then run:
   ```bash
   python scripts/bootstrap_admin.py --email you@example.com
   ```
8. **Enable MFA.** Turn on TOTP in the Auth settings, enroll the admin, then set `REQUIRE_ADMIN_MFA` to true.
9. **Verify.** Confirm that all three roles can connect, `ai_reader` cannot read `app.profiles`, public sign-up is refused, and the admin can log in.

### Gemini key
Create an API key in Google AI Studio. Choose a current model that supports tool calling and set it as `GEMINI_MODEL`.
