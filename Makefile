all: fmt lint db test

ci: sync-all fmt lint upgrade-db db test

sync:
	uv sync

sync-all:
	uv sync --all-groups

fmt:
	uv run ruff format
	uv run ruff check --select I --fix

lint:
	uv run ruff check .
	uv run mypy .

upgrade-db:
	uv run alembic upgrade head

db:
	uv run alembic check

test:
	uv run pytest

test-build:
	docker build -t tmp .
	docker rmi tmp:latest

seed:
	uv run python scripts/seed.py

restart-k8s:
	kubectl annotate externalsecret tokemons-api-secrets force-sync=$$(date +%s) --overwrite -n tokemons-api
	kubectl rollout restart deployment/tokemons-api-app -n tokemons-api
	kubectl rollout status deployment/tokemons-api-app -n tokemons-api --timeout=60s

seed-k8s:
	kubectl delete job tokemons-api-seed -n tokemons-api --ignore-not-found
	kubectl apply -f k8s/seed-job.yaml -n tokemons-api
	kubectl logs -n tokemons-api -l job-name=tokemons-api-seed -f
