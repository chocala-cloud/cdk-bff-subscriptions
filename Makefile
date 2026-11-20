CDK := npx --yes aws-cdk@2
DEV_PROFILE := avila-labs-dev
PROD_PROFILE := avila-labs-prod
COV_COLLECT := --cov --cov-report= --cov-fail-under=0

.PHONY: install format check-format typecheck lint-arch conventions test test-unit test-int test-func test-pkg test-infra coverage mutation package synth check diff-dev deploy-dev diff-prod deploy-prod diff-routes-dev deploy-routes-dev diff-routes-prod deploy-routes-prod deploy-github-stack-dev deploy-github-stack-prod migrate-identities-dev migrate-identities-prod

install:
	uv sync --all-groups && uv run pre-commit install
format:
	uv run ruff format . && uv run ruff check --fix .
check-format:
	uv run pre-commit run --all-files
typecheck:
	uv run mypy
lint-arch:
	uv run lint-imports
conventions:
	uv run complexipy
test:
	uv run pytest tests
test-unit:
	uv run pytest tests/unit
test-int:
	uv run pytest tests/integration
test-func:
	uv run pytest tests/functional
test-pkg: package
	uv run pytest tests/packaging
test-infra:
	uv run pytest tests/infra
# Only the second run appends: appending on the first would keep data from older runs
# Exit code 5 is "no tests collected": tests/integration stays empty until phase 2
coverage:
	uv run pytest tests/unit tests/infra $(COV_COLLECT)
	uv run pytest tests/integration $(COV_COLLECT) --cov-append || [ $$? -eq 5 ]
	uv run coverage report

mutation:
	rm -rf mutants && uv run mutmut run --max-children 1 $(MUTANTS) && uv run mutmut results
package:
	scripts/build_artifact.sh
# Code.from_asset(dist/web/package) needs the directory to exist
synth: package
	$(CDK) synth --quiet
check: check-format typecheck lint-arch conventions coverage synth
diff-dev:
	$(CDK) diff 'BffSubscriptions*-development' --profile $(DEV_PROFILE)

deploy-dev:
	$(CDK) deploy 'BffSubscriptions*-development' --profile $(DEV_PROFILE)

diff-prod:
	$(CDK) diff 'BffSubscriptions*-production' --profile $(PROD_PROFILE)

deploy-prod:
	$(CDK) deploy 'BffSubscriptions*-production' --profile $(PROD_PROFILE)

# ROUTES names one routes stack (Identity...); --exclusively leaves the stacks it reads from alone,
# and the stage goes too because it holds the route settings
diff-routes-dev:
	$(CDK) diff 'BffSubscriptions$(ROUTES)Routes-development' 'BffSubscriptionsStage-development' --profile $(DEV_PROFILE)

deploy-routes-dev:
	$(CDK) deploy --exclusively 'BffSubscriptions$(ROUTES)Routes-development' 'BffSubscriptionsStage-development' --profile $(DEV_PROFILE)

diff-routes-prod:
	$(CDK) diff 'BffSubscriptions$(ROUTES)Routes-production' 'BffSubscriptionsStage-production' --profile $(PROD_PROFILE)

deploy-routes-prod:
	$(CDK) deploy --exclusively 'BffSubscriptions$(ROUTES)Routes-production' 'BffSubscriptionsStage-production' --profile $(PROD_PROFILE)

deploy-github-stack-dev:
	$(CDK) deploy 'GithubAccessBffSubscriptions-development' --profile $(DEV_PROFILE)

deploy-github-stack-prod:
	$(CDK) deploy 'GithubAccessBffSubscriptions-production' --profile $(PROD_PROFILE)

# A dry run unless APPLY=1: copies the identities of cdk-modulith-core into the identities table
migrate-identities-dev:
	uv run python -m scripts.migrate_identities --env development --profile $(DEV_PROFILE) $(if $(APPLY),--apply)

migrate-identities-prod:
	uv run python -m scripts.migrate_identities --env production --profile $(PROD_PROFILE) $(if $(APPLY),--apply)
