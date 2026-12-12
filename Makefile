.PHONY: install data discovery options lint test

install:      ## Install dependencies
	pip install -r requirements.txt

data:         ## Build the simulated warehouse from the companion project (pinned commit, ~1 min)
	bash scripts/build_data.sh

discovery:    ## Who goes dark, who 1-day top-ups helped, where the extra fees came from
	python -m analysis.discovery

options:      ## Size options A-D by replaying the simulator, plus sensitivity checks (~30s)
	python -m analysis.options

lint:         ## Static checks
	ruff check .

test:         ## Run tests (run `make data` first)
	pytest
