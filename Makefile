.PHONY: install data lint test

install:      ## Install dependencies
	pip install -r requirements.txt

data:         ## Build the simulated warehouse from the companion project (pinned commit, ~1 min)
	bash scripts/build_data.sh

lint:         ## Static checks
	ruff check .

test:         ## Run tests (run `make data` first)
	pytest
