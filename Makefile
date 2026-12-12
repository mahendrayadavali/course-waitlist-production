.PHONY: install test lint typecheck security migrate run lock
install:
	python -m pip install -r requirements-dev.txt

test:
	coverage run -m pytest
	coverage report

lint:
	ruff check .

typecheck:
	mypy app --ignore-missing-imports

security:
	bandit -q -r app
	pip-audit -r requirements.txt

migrate:
	alembic upgrade head

run:
	uvicorn app.main:app --host 0.0.0.0 --port 8080

# Regenerate hash-pinned lock files after editing requirements*.txt (commit the .lock files).
lock:
	uv pip compile requirements.txt --generate-hashes --python-version 3.12 --python-platform x86_64-manylinux_2_28 --no-header -o requirements.lock
	uv pip compile requirements-dev.txt --generate-hashes --python-version 3.12 --python-platform x86_64-manylinux_2_28 --no-header -o requirements-dev.lock
