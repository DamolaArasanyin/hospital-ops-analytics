.PHONY: help install db-up db-down db-shell generate load sql eda report all test clean lint

PY ?= python

help:
	@echo "Hospital Operations Analytics - make targets"
	@echo "  install   install python dependencies"
	@echo "  db-up     start MySQL 8 container (docker compose)"
	@echo "  db-down   stop the container"
	@echo "  db-shell  open a mysql shell on the warehouse"
	@echo "  generate  rebuild data/raw/*.csv (deterministic)"
	@echo "  load      create schema, load CSVs, refresh views/procedures/marts"
	@echo "  sql       run sql/analysis/*.sql -> reports/sql_results/*.csv"
	@echo "  eda       charts + findings -> reports/figures, reports/findings.json"
	@echo "  report    build reports/hospital_ops_report.html"
	@echo "  all       full pipeline"
	@echo "  test      pytest"
	@echo "  clean     remove generated artefacts"

install:
	$(PY) -m pip install -r requirements.txt

db-up:
	docker compose up -d --wait

db-down:
	docker compose down

db-shell:
	docker compose exec mysql mysql -uanalyst -panalyst_pw hospital_ops

generate:
	$(PY) -m src.generate_data

load:
	$(PY) -m src.load_data

sql:
	$(PY) -m src.run_sql

eda:
	$(PY) -m src.eda

report:
	$(PY) -m src.build_report

all:
	$(PY) -m src.pipeline

test:
	$(PY) -m pytest -q

clean:
	rm -rf data/raw/*.csv reports/figures/*.png reports/sql_results/*.csv \
	       reports/findings.json reports/hospital_ops_report.html .pytest_cache
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
