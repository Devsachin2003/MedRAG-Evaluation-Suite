.PHONY: up dev-backend dev-frontend test lint build
up:
	docker compose up --build -d

dev-backend:
	cd backend && ../.venv/bin/uvicorn main:app --reload --host 127.0.0.1 --port 8000

dev-frontend:
	npm --prefix frontend run dev

test:
	.venv/bin/python -m pytest -q
	npm --prefix frontend test

lint:
	.venv/bin/ruff check backend evaluate_rag.py
	npm --prefix frontend run lint

build:
	npm --prefix frontend run build
