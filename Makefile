.PHONY: install test lint docker hello check check-plan audit audit-offline eval-baseline eval eval-compare

install:
	python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check .

docker:
	docker build -t tfaudit .

check:
	.venv/bin/python -m tfaudit.check ../demo-infra

check-plan:
	.venv/bin/python -m tfaudit.check ../demo-infra --plan

hello:
	.venv/bin/python -m tfaudit.hello ../demo-infra

audit:
	.venv/bin/tfaudit ../demo-infra

audit-offline:
	.venv/bin/tfaudit ../demo-infra --no-plan

MODEL ?= claude-haiku-5-5
PROMPT ?= v1

eval-baseline:
	.venv/bin/python eval/run_eval.py --baseline
	.venv/bin/python eval/run_eval.py --baseline --checkov-only

eval:  # make eval MODEL=claude-opus-5-5 PROMPT=v2
	.venv/bin/python eval/run_eval.py --model $(MODEL) --prompt $(PROMPT)

eval-compare:
	.venv/bin/python eval/compare.py
