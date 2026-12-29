# Ask Your Database

Ask a Postgres database questions in plain English. Row Level Security in the database, not the
AI model, decides which rows each person sees.

**Status: Ticket 1 (foundation, schema and RLS).** Sign-in, the agent and the dashboards come later.

## Develop and test

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/). On Windows, use WSL if App Control blocks
the `psycopg` DLL.

```bash
uv venv --python 3.12 ~/.venvs/askdb-t1
uv pip install -p ~/.venvs/askdb-t1/bin/python -r requirements-dev.txt
PYTHON=~/.venvs/askdb-t1/bin/python bash scripts/run_tests.sh
```

The runner lints, tests against throwaway Postgres 16 and 18 servers, and saves the log to
`test_results/`. CI tests against 17, the version Supabase uses. No test touches a hosted database.

To change a dependency, edit the `.in` file and run the command at the top of it.

## Set up the hosted database

Run the commands from this folder. Section numbers refer to `PROJECT_SPEC.md`.

1. Do section 8, steps 1-3 and 6, in the Supabase dashboard.
2. Apply the migration:
   ```bash
   npx supabase login
   npx supabase link --project-ref <PROJECT_REF>
   npx supabase db push --dry-run
   npx supabase db push
   ```
3. Set the three role passwords and build their connection strings (section 8, steps 4-5). Copy
   `.env.example` to `.env` and fill it in.
4. In one terminal, set `DB_URL_MIGRATIONS` to the `postgres` session pooler URL, then:
   ```bash
   python scripts/seed.py
   python scripts/bootstrap_admin.py --email you@example.com   # the user must exist in Auth
   ```
   Close that terminal afterwards. Never put this URL in `.env` or the hosted app.

`seed.py` changes nothing if data exists. `--reset` replaces **all** business data and restores the
default regions of the three seeded groups.
