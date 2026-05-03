.PHONY: run install-dev lint format typecheck test migrate-up migrate-down backup-db restore-db openapi-export openapi-check

run:
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

install-dev:
	pip install -e .[dev]

lint:
	ruff check .

format:
	black .
	ruff check --fix .

typecheck:
	mypy app

test:
	pytest

migrate-up:
	alembic upgrade head

migrate-down:
	alembic downgrade -1

backup-db:
	mkdir -p backups
	docker compose exec -T db pg_dump -U estore -d estore > backups/estore_$$(date +%Y%m%d%H%M%S).sql

restore-db:
	test -n "$(BACKUP_FILE)"
	docker compose exec -T db psql -U estore -d estore < $(BACKUP_FILE)

openapi-export:
	python scripts/export_openapi.py

openapi-check:
	python scripts/check_openapi_sync.py
