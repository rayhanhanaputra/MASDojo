# MASDojo convenience targets. See docs/deploy-kvm.md for the full KVM deploy.
.PHONY: help env dev dev-status dev-down dev-logs apps up up-core runner-dryrun runner-host lab-host demo-reset down logs ps test test-backend test-runner clean

ANDROID_BUILD_IMAGE ?= mingc/android-build-box:latest

# The host Android SDK (avd-up, runner-host, lab-host): ANDROID_SDK_ROOT or
# ANDROID_HOME if set, else the usual install locations.
ANDROID_SDK_ROOT ?= $(or $(ANDROID_HOME),$(firstword $(wildcard $(HOME)/Library/Android/sdk /opt/homebrew/share/android-commandlinetools /usr/local/share/android-commandlinetools $(HOME)/Android/Sdk)))
export ANDROID_SDK_ROOT
# Host targets use runner/.venv when it exists (pip install -e "runner[lab,device]";
# device brings the frida bindings the grader needs).
RUNNER_PY := $(if $(wildcard runner/.venv/bin/python),$(CURDIR)/runner/.venv/bin/python,python)

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

env: ## Create .env with fresh secrets if missing
	@test -f .env || (cp .env.example .env && \
		sed -i.bak "s|^JWT_SECRET=.*|JWT_SECRET=$$(openssl rand -hex 32)|" .env && \
		sed -i.bak "s|^MASTER_KEY=.*|MASTER_KEY=$$(openssl rand -base64 32 | tr '+/' '-_')|" .env && \
		sed -i.bak "s|^INSTALL_SALT=.*|INSTALL_SALT=$$(openssl rand -hex 16)|" .env && \
		rm -f .env.bak && echo "wrote .env")

apps: ## Build the vulnerable target APKs (needs Docker; no host Android SDK)
	docker run --rm -v "$$PWD":/work -w /work $(ANDROID_BUILD_IMAGE) bash infra/build-apps.sh

up: env ## Build + start the FULL stack (requires a KVM host for the runner)
	docker compose up --build -d

up-core: env ## Start everything EXCEPT the runner (works without KVM, e.g. on macOS)
	docker compose up --build -d db redis backend frontend

dev: ## Everything for a local demo in one go: docker, stack, emulator, lab agent, grader (safe to re-run)
	@bash infra/dev.sh up

dev-status: ## What is running
	@bash infra/dev.sh status

dev-down: ## Stop the lab agent and grader (dev-down ALL=1 also stops the stack and emulator)
	@bash infra/dev.sh down $(if $(ALL),--all,)

dev-logs: ## Follow the lab agent and grader logs
	@bash infra/dev.sh logs

solo: env ## Run for a single local participant: no login, straight to the curriculum
	@if grep -q '^SOLO_MODE=' .env; then sed -i.bak 's|^SOLO_MODE=.*|SOLO_MODE=true|' .env && rm -f .env.bak; else echo 'SOLO_MODE=true' >> .env; fi
	@grep -qE '^INSTALL_SALT=.+' .env || (echo "INSTALL_SALT=$$(openssl rand -hex 16)" >> .env && sed -i.bak '/^INSTALL_SALT=$$/d' .env && rm -f .env.bak)
	@test -f apps/vaultbank/MASDojo.apk || (echo ">> building the target APK once for the reverse-engineering tasks (uses Docker)..." && $(MAKE) apps)
	docker compose --profile lab up --build -d db redis backend frontend vulnapi lab
	@echo "MASDojo (solo) is up -> http://localhost:5173  (no login; Lab 3 API -> http://localhost:8091)"
	@echo "Next, on this host: make avd-up, then make runner-host and make lab-host (two terminals)."

runner-dryrun: ## Start a no-emulator grader (grades flag/static_assert tasks; macOS-friendly)
	docker compose --profile dryrun up --build -d runner-dryrun

doctor: ## Pre-flight: check your machine has everything for the workshop
	bash infra/preflight.sh

avd-up: ## Provision a local AVD (rooted + frida) for live Frida/RASP grading
	bash infra/avd-up.sh

avd-check: ## Pre-flight: confirm the local AVD is ready for live grading
	bash infra/avd-check.sh

runner-host: ## Run the grader on THIS host in attach mode against the local AVD (no KVM)
	cd runner && RUNNER_ATTACH=true \
		DATABASE_URL="postgresql+psycopg://masdojo:masdojo@localhost:5432/masdojo" \
		REDIS_URL="redis://localhost:6379/0" \
		TASKS_ROOT="$(CURDIR)/tasks" \
		ARTIFACTS_DIR="$(CURDIR)/runner/artifacts" \
		INSTALL_SALT="$$(grep -E '^INSTALL_SALT=' ../.env | cut -d= -f2-)" \
		$(RUNNER_PY) -m runner.worker

lab-host: ## Run the lab agent on THIS host: live device screen, input and the lab proxy in the browser
	cd runner && REDIS_URL="redis://localhost:6379/0" \
		TASKS_ROOT="$(CURDIR)/tasks" \
		INSTALL_SALT="$$(grep -E '^INSTALL_SALT=' ../.env | cut -d= -f2-)" \
		GRPC_VERBOSITY=ERROR \
		$(RUNNER_PY) -m runner.lab.agent

demo-reset: ## Wipe all progress + lab state for a clean demo (keeps tasks, keys, settings)
	docker compose exec -T db psql -U masdojo -q -c "delete from submissions; delete from progress; delete from hint_usage; delete from lab_sessions;"
	docker compose exec -T redis sh -c 'for p in "masdojo:lab:flow*" "masdojo:lab:termout:*" "masdojo:lab:done:*" "masdojo:lab:touched:*" "masdojo:lab:viewed:*" "masdojo:lab:prep:*" "masdojo:lab:sink" "masdojo:lab:intercept" "masdojo:lab:pending" "masdojo:lab:decision:*" "masdojo:lab:active" "masdojo:lab:screen:last"; do redis-cli --scan --pattern "$$p" | while read k; do redis-cli del "$$k" >/dev/null; done; done'
	-docker compose exec -T lab sh -c 'rm -rf /work/* /tmp/.bash_history_lab'
	-adb -s $${EMULATOR_SERIAL:-emulator-5554} shell 'pm clear org.masdojo.vaultbank; pm clear org.masdojo.pulse; rm -f /sdcard/Download/vaultbank.ab; settings put global http_proxy :0; input keyevent 3' >/dev/null
	@echo "clean: no progress, no lab sessions, fresh apps. Reload the browser."

down: ## Stop the stack
	docker compose down

logs: ## Tail all logs
	docker compose logs -f

ps: ## Show service status
	docker compose ps

test: test-backend test-runner ## Run all test suites

test-backend: ## Run backend tests
	cd backend && python -m pytest -q

test-runner: ## Run runner tests (dry-run)
	cd runner && RUNNER_DRY_RUN=true python -m pytest -q

clean: ## Stop the stack and remove volumes (wipes the database)
	docker compose down -v
