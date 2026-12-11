PYTHON_INTERPRETER ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
APHIAM = $(PYTHON_INTERPRETER) -m aphiam.run.cli

# Optional overrides (the `aphiam` command takes the same as flags):
#   REGION=korea               configs/regions/<region>.yaml
#   SCENARIOS=scenarios        where the GCAM scenarios are
#   RUN_DIR=<folder>           default results/runs/aphiam/<region>
#   REFERENCE=<label>          the scenario every other one is compared with
#   INMAP_ITERATIONS=0         0 runs InMAP to convergence
#   INMAP_WORKERS=1            InMAP simulations in parallel
#   POPULATION=gcam|baseline   population source of the health step
#   SOURCE="ROLE=<path>"       install a local checkout of a data package (make install-data)
#   ALLOW_UNPINNED=1           run with a data package that is not at its pinned commit
#   CLUSTER=folder             write the InMAP jobs as a folder for a Slurm cluster
#   CLUSTER_CONFIG=della       the cluster in configs/clusters/ that folder is written for
#   FOLDER=<cluster folder>    the folder `make collect` and the della targets act on (the
#                              della targets default to the newest)
#   TASKS=3,7                  `make della` submits only these tasks (to run failed ones again)
#   DRY_RUN=1                  the della targets print their ssh and rsync commands only
REGION ?= korea
SCENARIOS ?= scenarios
RUN_OPTIONS = --region $(REGION) --scenarios-dir $(SCENARIOS) \
	--iterations $(or $(INMAP_ITERATIONS),0) --workers $(or $(INMAP_WORKERS),1) \
	$(if $(RUN_DIR),--run-dir $(RUN_DIR),) $(if $(REFERENCE),--reference $(REFERENCE),) \
	$(if $(POPULATION),--population $(POPULATION),) $(if $(ALLOW_UNPINNED),--allow-unpinned,) \
	$(if $(CLUSTER),--cluster $(CLUSTER),) $(if $(CLUSTER_CONFIG),--cluster-config $(CLUSTER_CONFIG),)
REMOTE_OPTIONS = $(FOLDER) --region $(REGION) $(if $(RUN_DIR),--run-dir $(RUN_DIR),) \
	$(if $(DRY_RUN),--dry-run,)

.PHONY: help install install-data inmap-install scenarios run activity emissions inmap collect \
	health correct compare report della-setup della della-status della-fetch format lint \
	test check clean

help:
	@awk 'BEGIN {FS = ":.*?## "} /^##@/ {printf "\n\033[1m%s\033[0m\n", substr($$0, 5)} \
		/^[a-zA-Z-]+:.*?## / {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

##@ Setup: `make install inmap-install`, then drop GCAM scenarios into scenarios/

install:  ## Create .venv with APHIAM and the region's pinned data packages
	python3 -m venv .venv
	.venv/bin/python -m pip install -U pip
	.venv/bin/python -m pip install -e ".[dev]"
	$(MAKE) install-data PYTHON_INTERPRETER=.venv/bin/python

install-data:  ## Install the region's data packages at their pinned commits
	$(APHIAM) install --region $(REGION) $(foreach s,$(SOURCE),--source $(s))

inmap-install:  ## Install InMAP and its data into .cache/inmap (says the size first)
	$(APHIAM) inmap --region $(REGION)

scenarios:  ## List the scenarios in scenarios/ and the label each will carry
	$(APHIAM) scenarios --scenarios-dir $(SCENARIOS)

##@ Run (results/runs/aphiam/<region>/)

run:  ## Every step: activity, emissions, InMAP, correction, health, comparison, report
	$(APHIAM) run all $(RUN_OPTIONS)

activity:  ## Read every scenario's GCAM activity for the region
	$(APHIAM) run activity $(RUN_OPTIONS)

emissions:  ## Turn the activity into InMAP-ready emissions with the region's emissions package
	$(APHIAM) run emissions $(RUN_OPTIONS)

inmap:  ## Run InMAP on every scenario-year (CLUSTER=folder writes the jobs for a cluster)
	$(APHIAM) run inmap $(RUN_OPTIONS)

collect:  ## Check and bring in a cluster folder's InMAP outputs (FOLDER=<cluster folder>)
	$(if $(FOLDER),,$(error name the cluster folder: make collect FOLDER=<folder>))
	$(APHIAM) cluster collect $(FOLDER) $(if $(RUN_DIR),--run-dir $(RUN_DIR),)

correct:  ## Bias-correction terms per InMAP cell, when the region config has a correction block
	$(APHIAM) run correct $(RUN_OPTIONS)

health:  ## Exposure, population and deaths of every scenario against the reference
	$(APHIAM) run health $(RUN_OPTIONS)

compare:  ## Compare the reference scenario's InMAP simulation with the region's monitors
	$(APHIAM) run compare $(RUN_OPTIONS)

report:  ## Tables and figures from the health step
	$(APHIAM) run report $(RUN_OPTIONS)

##@ Della (docs/how-to/run_on_a_cluster.md): della-setup once. Each run: make run CLUSTER=folder, then these in order

della-setup:  ## Check the login and, on Della, Python, APHIAM and InMAP, with the fix for each
	$(APHIAM) cluster setup --cluster-config $(or $(CLUSTER_CONFIG),della) $(if $(DRY_RUN),--dry-run,)

della:  ## Copy a cluster folder to Della and submit it (the newest, or FOLDER=<folder>)
	$(APHIAM) cluster run $(REMOTE_OPTIONS) $(if $(TASKS),--tasks $(TASKS),)

della-status:  ## How each task of the submitted folder stands
	$(APHIAM) cluster status $(REMOTE_OPTIONS)

della-fetch:  ## Copy the folder's outputs back from Della and collect them into the run
	$(APHIAM) cluster fetch $(REMOTE_OPTIONS)

##@ Maintenance

format:  ## Apply the formatter and fix import order
	$(PYTHON_INTERPRETER) -m ruff check --select I --fix src tests
	$(PYTHON_INTERPRETER) -m ruff format src tests

lint:  ## Check formatting and lint
	$(PYTHON_INTERPRETER) -m ruff format --check src tests
	$(PYTHON_INTERPRETER) -m ruff check src tests

test:  ## Run the test suite
	$(PYTHON_INTERPRETER) -m pytest -q

check: format lint test  ## Everything that must pass before a commit

clean:  ## Remove caches and build artifacts (never .cache/, results/ or scenarios/)
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info
