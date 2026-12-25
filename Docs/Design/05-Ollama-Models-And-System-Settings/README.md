# 05 Ollama models and system settings

Covers three things the Dashboard page uses: checking and installing the Ollama models, the install test, and the system settings store that holds runtime configuration.

## Where the models live

`OLLAMA_DEPLOYMENT` chooses the targets:

| Value | Targets | Notes |
|---|---|---|
| `local` (default) | `OLLAMA_LOCAL_URL` (default `http://127.0.0.1:11434`) | |
| `each_node` | every URL in `OLLAMA_NODE_URLS` (comma-separated) | Empty list is an error. |
| `dedicated_server` | `OLLAMA_SERVER_URL` | Empty URL is an error. |

An unknown value falls back to `local` and the status response says so in `note`.

Models checked: the chat model (`OLLAMA_MODEL`, default `qwen2.5:latest`) and the embedding model (`EMBEDDING_MODEL`, default `nomic-embed-text:latest`). A name matches with or without `:latest`.

Code: `services/ollama_install.py`, `routers/v2_system_ollama.py`.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/v2/system/ollama/status` | Per target: reachable, models present, error. Also `deployment`, `chat_model`, `embedding_model`, `test_model`, `all_ready`. |
| `POST` | `/v2/system/ollama/install` | Pulls the configured chat model on each target. Returns 202 with a job. |
| `POST` | `/v2/system/ollama/self-test` | Install test (below). Returns 202 with a job. |
| `GET` | `/v2/system/ollama/jobs/{job_id}` | Job state. Install jobs have `kind` `install`; test jobs have `kind` `self_test`. 404 when unknown. |

All routes use the API key check like the other v2 routes.

## Install and install test

- **Install** pulls the model with the Ollama API, one target after another, and keeps the last 20 progress lines per target. A second install of the same model to the same targets returns the running job.
- **Install test** checks that a target can load a model and answer. On each target:
  1. If `OLLAMA_TEST_MODEL` (default `qwen2.5:0.5b`, about 400 MB) is missing, pull it. If it is already there, leave it alone.
  2. Send one short prompt and record the reply.
  3. Remove the model, but only if the test pulled it.
  A target whose reply is empty, or whose pull fails, is marked failed. A model the test pulled is kept in that case so it can be inspected.

## System settings store

Runtime settings live in one store, loaded once at startup into memory. Reads come from the cache. A write updates the cache, then persists; if persisting fails, the cache is rolled back.

| Setting | Default |
|---|---|
| `SYSTEM_SETTINGS_STORE` | `json` (or `db` for SQLite) |
| `SYSTEM_SETTINGS_JSON_PATH` | `ephemeral_data/system_runtime_data/system_settings.json` |
| `SYSTEM_SETTINGS_DB_PATH` | `ephemeral_data/system_runtime_data/system_settings.db` |

The JSON file is written through a temp file and `os.replace`. The contents of `ephemeral_data/system_runtime_data/` are gitignored; only `.gitkeep` is committed.

## DAO layer

- `core/dao/system/system_settings_dao.py`: the `SystemSettingsDao` interface. Every method takes one `AppReqCtx`.
- `core/dao/system/system_settings_dao_impl.py`: the implementation, a singleton that picks the JSON or DB store. `load_system_settings_cache()` is called from the API lifespan.
- `core/dao/objects_factory.py`: `ObjectsFactory` holds the singleton instance for each DAO interface. Services and routers get a DAO with `get_dao(Interface)`, not by constructing the implementation.
- `common/dtos/app_dtos.py`: `AppReq`, `AppResp`, and `AppReqCtx`. `AppReqCtx` has `req` (an `AppReq`), `resp` (an `AppResp`), and `ctxData`. Each has a `ctxData` dict of string keys to any values.

## Dashboard page

Data Management > Dashboard (`/data-management/dashboard`). It has one accordion, "Ollama model":
- A short "Why we need this" list.
- Deployment, the configured models, and a table with one row per target.
- An amber warning with an **Install** button when a reachable target is missing the chat model. The button starts an install job and polls it every 2 seconds.
- An **Install test** box. Its border is red while the test runs, green when it completes, and amber when it fails.

Code: `Portals/health_care_ontology_admin/src/app/pages/data-management/dashboard/dashboard.ts`.

## Known limits

- `each_node` and `dedicated_server` are tested only with stub clients. No test has run against real remote Ollama servers.
- Job state (installs and tests) is held in memory and is lost on restart.
- The test model is removed only when the test pulled it. A model that was already installed is never removed.
- The settings DB store is covered by tests with a temporary SQLite file. It has not been run as the live store.

## Ollama servers and the start script

Data Management > Systems Administration > Ollama Server shows one accordion per Ollama server. Each accordion shows whether the server is running, its models, its log path, and a Start Ollama button when it is not running.

- `GET /v2/system/ollama/servers` lists the servers with `running`, `models`, `log_path` and `script_path`. A server counts as running when its `/api/tags` answers.
- `POST /v2/system/ollama/servers/{id}/start` returns 202 at once. It runs `scripts/ollama/start_ollama.sh <log> <pid file>` with `OLLAMA_HOST` set from the server URL and a new session. The script starts `ollama serve` in the background and exits, so the API process does not hold the server. The page polls the list until the server answers.
- The server list is in `services/ollama_server.py` (`server_defs`). It has one server, `local`, today. Add an entry there for another server; the page then shows another accordion.
- Logs and pid files go to `<system_runtime_dir>/ollama/<id>.log` and `<id>.pid`.
- Startup is slow on Apple silicon when the model runs on the CPU. The README note on checking the GPU explains how to confirm it.

