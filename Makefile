.PHONY: setup test lint run demo eval
setup:
	uv venv .venv --python 3.12
	uv pip install --python .venv/bin/python -e ".[dev]"
test:
	.venv/bin/python -m pytest tests -q
lint:
	.venv/bin/ruff check src tests || true
run:
	PYTHONPATH=src .venv/bin/uvicorn ragsuite.api:app --port 8000
demo:
	PYTHONPATH=src .venv/bin/python -m ragsuite.__main__
eval:
	PYTHONPATH=src .venv/bin/python -m ragsuite.__main__ --eval
