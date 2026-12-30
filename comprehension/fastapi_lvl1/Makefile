VENV := .venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
STAMP := $(VENV)/.installed

.PHONY: all install run test freeze clean

all: run

$(STAMP): requirements.txt
	@test -d $(VENV) || python3 -m venv $(VENV)
	$(PIP) install -r requirements.txt
	@touch $(STAMP)

install: $(STAMP)

run: install
	$(PYTHON) -m uvicorn main:app --reload

test: install
	$(PYTHON) -m pytest -v

freeze:
	$(PIP) freeze > requirements.txt

clean:
	rm -rf $(VENV) .pytest_cache
	find . -type d -name "__pycache__" -exec rm -rf {} +