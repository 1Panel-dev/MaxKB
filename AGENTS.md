# MaxKB-v3

MaxKB (Max Knowledge Brain) is an open-source platform for building enterprise AI agents with RAG pipelines, agentic workflows, and MCP tool-use capabilities.

## Agent Instructions

- This file is the shared source of repository instructions for all coding agents.
- For changes under `ui/`, read and follow `ui/AGENTS.md` before editing or reviewing frontend code.
- Keep tool-specific entry files such as `CLAUDE.md` small; shared project rules belong here or in the applicable nested `AGENTS.md`.

## Tech Stack

**Backend** — Python, Django, Django REST Framework, LangChain, LangGraph, Celery and uv.
See [pyproject.toml](pyproject.toml) for Python and dependency versions.

**Frontend** — Vue, TypeScript, Vite, Element Plus, Pinia and Vue Router.
See [ui/package.json](ui/package.json) for Node.js and dependency versions.

**Infrastructure** — PostgreSQL with pgvector and Redis.

## Project Structure

```
apps/                    # Django backend
  application/           # AI agents & applications
  knowledge/             # Knowledge base & document management
  chat/                  # Chat functionality & MCP integration
  models_provider/       # LLM provider integrations (OpenAI, Anthropic, etc.)
  common/                # Shared utilities, auth, caching, chunking
  maxkb/                 # Django settings, URL routing, config
  ops/                   # Celery task queue configuration
  users/                 # User management
  tools/                 # Tool/function management
ui/                      # Vue.js frontend
  src/
    api/                 # API client services
    views/               # Page views
      workflow/          # Full-screen workflow editor
    components/          # Vue components
    workflow-canvas/     # Workflow canvas and nodes
installer/               # Docker build scripts and startup scripts
main.py                  # Application entry point
```

## Development Setup

### Backend

For a standalone checkout, run backend commands from the community repository root. For an
integrated deployment, use the parent project's backend entry points and environment.
Both `main.py dev` and `main.py start` collect static files and apply pending migrations
before starting services.

```bash
uv sync
uv run python main.py dev
uv run python apps/manage.py runserver 0.0.0.0:8080  # skip static collection and migrations
uv run python apps/manage.py migrate                 # apply migrations only
uv run python main.py dev local_model                # local model development server
```

### Frontend

Follow [the frontend validation rules](ui/AGENTS.md#验证) and [command reference](ui/README.md).
From `ui/`, run `npx eslint <changed-files>` and `npm run type-check` for Vue or TypeScript changes.
Run the relevant production builds for changes that affect an entry point or its build.

```bash
cd ui
npm install
npm run dev        # Admin dev server
npm run chat       # Chat dev server
npm run build      # Admin production build
npm run build-chat # Chat production build
npm run format     # Prettier
```

### Service Management

```bash
uv run python main.py start all -d   # web + celery
uv run python main.py start web -d   # web only
uv run python main.py start task -d  # celery worker
```

### Docker

```bash
docker build -f installer/Dockerfile -t maxkb:latest .
```

## Configuration

Key environment variables (see `.env`):

| Variable                                                | Description            |
| ------------------------------------------------------- | ---------------------- |
| `MAXKB_DB_HOST` / `MAXKB_DB_PORT`                       | PostgreSQL connection  |
| `MAXKB_DB_NAME` / `MAXKB_DB_USER` / `MAXKB_DB_PASSWORD` | PostgreSQL credentials |
| `MAXKB_REDIS_HOST` / `MAXKB_REDIS_PORT`                 | Redis connection       |

Settings files:

- `apps/maxkb/conf.py` — main config manager (reads env vars)
- `apps/maxkb/settings/base/web.py` — Django settings
- `apps/maxkb/settings/lib.py` — Celery/Redis settings

## Testing

```bash
cd apps && python manage.py test
cd apps && python manage.py test knowledge.tests.retrieval
cd apps && python manage.py test knowledge.tests.retrieval.test_vector_metadata
```

Keep backend tests in each app's `tests/` package with `test_*.py` modules. Apps with a single
legacy `tests.py` can be converted when adding more modules. Knowledge tests are grouped into
`documents/`, `imports/`, `assets/`, `retrieval/`, and `sync/`; knowledge-base creation and editing
tests live in `tests/test_knowledge.py`. Every test directory needs an `__init__.py`; keep it free
of test imports to avoid duplicate discovery. Shared test fixtures belong in helper modules,
not in another test module.

## Code Style

- Python: Ruff linter, line length 120 (`pyproject.toml`)
- TypeScript/Vue: ESLint + Prettier (`ui/`)
- Migrations in `apps/*/migrations/`

## Key Concepts

- **Knowledge Base**: Documents are chunked, embedded, and stored in PostgreSQL with pgvector for semantic search.
- **Applications/Agents**: Built on top of knowledge bases; support workflow-based and RAG-based configurations.
- **Models Provider**: Abstraction layer in `apps/models_provider/` supporting 10+ LLM providers via LangChain.
- **MCP**: Model Context Protocol tools integrated via `langchain-mcp-adapters` in `apps/chat/mcp/`.
- **Task Queue**: Heavy document processing runs async via Celery workers.

## Internationalization

Translations in `apps/locales/` (zh_CN, en_US, zh_Hant) and `ui/src/locales/`.
