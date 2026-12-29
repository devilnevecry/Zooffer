SHELL := /bin/bash
export UV_CACHE_DIR ?= $(CURDIR)/.cache/uv
export npm_config_cache ?= $(CURDIR)/.cache/npm
export XDG_CACHE_HOME ?= $(CURDIR)/.cache
export UV_SYSTEM_CERTS ?= true
export PYTHONPATH := apps/api
PY := .venv/bin/python
.PHONY: install dev serve test-db test fmt check schema build verify e2e audit db stop
install:
	uv sync --locked
	npm ci --no-fund
db:
	scripts/db dev up -d --wait
	scripts/run dev -m zooffer.db
dev: install
	$(MAKE) db build serve
serve:
	scripts/run dev -m uvicorn zooffer.main:app --host 127.0.0.1 --port 3000 --no-access-log --no-proxy-headers
stop:
	scripts/db dev stop
	scripts/db test stop
test-db:
	scripts/db test up -d --wait
	scripts/run test -m zooffer.db
test: test-db
	scripts/run test -m pytest -q
fmt:
	.venv/bin/ruff check --fix apps/api qa
	.venv/bin/ruff format apps/api qa
	npm run format
schema:
	scripts/local-env test
	scripts/run test -m zooffer.schema
	npm run api
build:
	npm run build
check:
	.venv/bin/ruff check apps/api qa
	.venv/bin/ruff format --check apps/api qa
	.venv/bin/mypy apps/api qa
	npm run lint
e2e: test-db
	npm run e2e
verify: check build test e2e
audit:
	npm run audit
	.venv/bin/pip-audit --local --progress-spinner off
