.PHONY: install data discovery lint test

install:      ## Install dependencies
	pip install -r requirements.txt

data:         ## Build the simulated warehouse from the companion project (pinned commit, ~1 min)
	bash scripts/build_data.sh

discovery:    ## Who goes dark, who 1-day top-ups helped, where the extra fees came from
	python -m analysis.discovery

lint:         ## Static checks
	ruff check .

test:         ## Run tests (run `make data` first)
	pytest
