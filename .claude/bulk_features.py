import urllib.request, json, sys

BASE = "http://localhost:8888/api/projects/acropolis-ci"

def post(path, body):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))

def get(path):
    req = urllib.request.Request(BASE + path, method="GET")
    with urllib.request.urlopen(req) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))

# Features in dependency order (name -> deps by name)
features_spec = [
    {
        "category": "foundation",
        "name": "pytest-config",
        "description": "Create pytest.ini and requirements-dev.txt for the test suite. pytest.ini must set asyncio_mode=auto (tests use pytest-asyncio), testpaths=tests, ignore benchmark by default, and enable verbose output. requirements-dev.txt must include: pytest>=7.0.0, pytest-asyncio>=0.23.0, pytest-cov>=4.0.0, nats-py>=2.0.0, cryptography>=41.0.0, PyJWT>=2.8.0, neo4j, pyserial, pyusb, flake8, black, bandit, safety.",
        "steps": [
            "Create pytest.ini at project root with [pytest] section: asyncio_mode=auto, testpaths=tests, addopts=-v --tb=short, markers for unit and integration",
            "Create requirements-dev.txt consolidating all test dependencies across all services plus dev tools (flake8, black, bandit, safety, pytest-cov)"
        ],
        "dep_names": [],
        "priority": 1
    },
    {
        "category": "github-actions",
        "name": "workflow-docker-build",
        "description": "Create .github/workflows/docker-build.yml. Builds all Docker images in the stack for linux/arm64 (target: NVIDIA Jetson, Orange Pi, Khadas VIM4) and linux/amd64. Uses docker buildx with QEMU emulation. Services to build: discovery, system-graph, auth-service, provisioning-service, test-watcher. Does NOT push to registry (no secrets needed). Validates that all images build successfully. Triggers on push to main and on changes to services/** or docker-compose.yml.",
        "steps": [
            "Create docker-build.yml with path-based trigger: services/** or docker-compose.yml",
            "Set up QEMU and Docker Buildx for multi-arch builds",
            "Build each service image for linux/amd64,linux/arm64 with --load=false (just validate build)",
            "Add matrix strategy over service names for cleaner output"
        ],
        "dep_names": [],
        "priority": 3
    },
    {
        "category": "foundation",
        "name": "makefile",
        "description": "Create a Makefile with standard targets: test (run all unit tests), test-integration (run integration tests with docker), test-coverage (pytest with --cov), lint (flake8 + black --check), format (black .), build (docker-compose build), up (docker-compose up -d), down (docker-compose down), logs (docker-compose logs -f), clean (remove __pycache__, .pytest_cache). Uses SIMULATED=true for integration tests.",
        "steps": [
            "Create Makefile at project root with all targets documented",
            "Ensure test target runs: pytest tests/ --ignore=tests/benchmark -v",
            "Ensure test-integration target exports SIMULATED=true, starts docker-compose, waits 15s, runs pytest tests/test_discovery.py, tears down"
        ],
        "dep_names": ["pytest-config"],
        "priority": 2
    },
    {
        "category": "github-actions",
        "name": "workflow-unit-tests",
        "description": "Create .github/workflows/unit-tests.yml. This workflow runs on push and pull_request to main. It runs test_auth_service.py and test_provisioning_service.py WITHOUT Docker (pure unit tests, in-process fake NATS). Steps: checkout, setup Python 3.11, pip install -r requirements-dev.txt, pytest tests/test_auth_service.py tests/test_provisioning_service.py -v --tb=short. No secrets needed.",
        "steps": [
            "Create .github/workflows/ directory",
            "Create unit-tests.yml: triggers on push/PR to main, python 3.11, install requirements-dev.txt, run unit tests only",
            "Add status badge URL comment at top of workflow file"
        ],
        "dep_names": ["pytest-config"],
        "priority": 3
    },
    {
        "category": "github-actions",
        "name": "workflow-lint",
        "description": "Create .github/workflows/lint.yml. Runs flake8 and black --check on all Python files in services/ and tests/. Create .flake8 config file: max-line-length=100, ignore E203 W503, exclude __pycache__ .git .claude. Runs on push/PR to main.",
        "steps": [
            "Create .flake8 at project root with max-line-length=100 and exclusions",
            "Create lint.yml: checkout, python 3.11, pip install flake8 black, run flake8 services/ tests/, run black --check services/ tests/"
        ],
        "dep_names": ["pytest-config"],
        "priority": 3
    },
    {
        "category": "github-actions",
        "name": "workflow-integration-tests",
        "description": "Create .github/workflows/integration-tests.yml. Runs on push/PR to main. Uses docker-compose with SIMULATED=true to test the discovery service publishing to NATS. Steps: checkout, setup Docker Buildx, start docker-compose stack (docker compose up -d --build), wait for services (sleep 20), run pytest tests/test_discovery.py -v, docker compose down. Needs no secrets. Uses ubuntu-latest runner.",
        "steps": [
            "Create integration-tests.yml with docker-compose startup sequence",
            "Add SIMULATED=true env var to docker compose up step",
            "Add 20-second wait after docker compose up before running pytest",
            "Add docker compose logs step on failure for debugging",
            "Tear down with docker compose down after tests"
        ],
        "dep_names": ["pytest-config", "workflow-unit-tests"],
        "priority": 4
    },
    {
        "category": "code-quality",
        "name": "pre-commit-config",
        "description": "Create .pre-commit-config.yaml with hooks: trailing-whitespace, end-of-file-fixer, check-yaml, check-json, black (python formatting), flake8 (linting), bandit (security scan on services/). Add pre-commit to requirements-dev.txt. Add pre-commit install instruction to DEVELOPMENT.md.",
        "steps": [
            "Create .pre-commit-config.yaml with standard hooks plus black, flake8, bandit",
            "Ensure bandit is scoped to services/ only (exclude tests/benchmark which uses API keys)",
            "Create DEVELOPMENT.md with setup instructions: clone, pip install -r requirements-dev.txt, pre-commit install, make up"
        ],
        "dep_names": ["pytest-config", "makefile"],
        "priority": 4
    },
    {
        "category": "ci-manager",
        "name": "ci-manager-complete",
        "description": "Complete the ci-manager.py script that already exists in the ci-orchestration branch. It currently does docker startup checks only. Add: (1) actual pytest execution per worktree after docker startup, capturing exit code and stdout/stderr, (2) a results table printed to stdout showing worktree | docker_status | test_status | test_count, (3) on overall pass, call gh pr create to propose merging the worktree branch to main with a summary of what passed. The WORKTREES list in ci-manager.py should be read dynamically from git worktree list output rather than hardcoded.",
        "steps": [
            "Read worktrees dynamically: subprocess.run(['git', 'worktree', 'list', '--porcelain'])",
            "After docker startup check passes, run: pytest tests/ --ignore=tests/benchmark -v --tb=short and capture output",
            "Build a results dict per worktree: {path, branch, docker_ok, tests_passed, tests_failed, output}",
            "Print ASCII table of results at end",
            "For any worktree where all tests pass and branch != main, run gh pr create with CI pass title and test summary body"
        ],
        "dep_names": ["pytest-config", "makefile"],
        "priority": 5
    },
    {
        "category": "github-actions",
        "name": "workflow-orchestrator",
        "description": "Create .github/workflows/test-all-worktrees.yml. This is the top-level CI orchestrator. It triggers the unit-tests, integration-tests, lint, and docker-build workflows in sequence and reports a combined pass/fail. It also runs on a schedule (daily at 2am UTC). Uses workflow_call or needs: dependencies between jobs. Produces a summary in the GitHub Actions job summary using echo to GITHUB_STEP_SUMMARY.",
        "steps": [
            "Create test-all-worktrees.yml as the primary workflow, triggered on push/PR/schedule",
            "Define jobs: lint (first), unit-tests (parallel with lint), integration-tests (needs unit-tests), docker-build (parallel with integration-tests)",
            "Add a final summary job that needs all others, writes pass/fail table to GITHUB_STEP_SUMMARY",
            "Add workflow_dispatch trigger so it can be run manually from GitHub UI"
        ],
        "dep_names": ["workflow-unit-tests", "workflow-integration-tests", "workflow-lint", "workflow-docker-build"],
        "priority": 5
    },
    {
        "category": "readme",
        "name": "readme-ci-badges",
        "description": "Update README.md to add CI status badges at the top for each workflow (unit-tests, integration-tests, lint, docker-build). Add a Development section with quick-start commands using the Makefile. Add a CI/CD section explaining the workflow orchestration and worktree testing strategy.",
        "steps": [
            "Add GitHub Actions badge markdown for each workflow at top of README.md",
            "Add Development section: git clone, pip install -r requirements-dev.txt, pre-commit install, make up, make test",
            "Add CI/CD section explaining the test-all-worktrees orchestrator and the AutoForge execution model"
        ],
        "dep_names": ["workflow-orchestrator", "makefile"],
        "priority": 6
    }
]

name_to_id = {}
results = []

for spec in features_spec:
    dep_ids = [name_to_id[n] for n in spec["dep_names"]]
    body = {
        "category": spec["category"],
        "name": spec["name"],
        "description": spec["description"],
        "steps": spec["steps"],
        "dependencies": dep_ids,
        "priority": spec["priority"]
    }
    status, resp = post("/features", body)
    if status in (200, 201):
        fid = resp.get("id") or resp.get("feature_id")
        name_to_id[spec["name"]] = fid
        results.append({"name": spec["name"], "status": status, "id": fid})
        print(f"  OK  [{status}] {spec['name']} -> id={fid}")
    else:
        results.append({"name": spec["name"], "status": status, "error": resp})
        print(f"  ERR [{status}] {spec['name']}: {json.dumps(resp)[:200]}")

print("\n--- Summary ---")
for r in results:
    print(r)
