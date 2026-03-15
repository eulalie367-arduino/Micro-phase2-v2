# Development Setup

Getting started with Project Acropolis development.

## Prerequisites

- Python 3.10+
- Docker and Docker Compose
- Git

## Setup

1. **Clone the repository:**

   ```bash
   git clone <repo-url>
   cd Micro
   ```

2. **Install development dependencies:**

   ```bash
   pip install -r requirements-dev.txt
   ```

3. **Install pre-commit hooks:**

   ```bash
   pre-commit install
   ```

   This enables automatic code quality checks on every commit, including:
   - Trailing whitespace removal
   - End-of-file newline enforcement
   - YAML and JSON validation
   - Black (Python formatting)
   - Flake8 (Python linting)
   - Bandit (security scanning on `services/`)

4. **Start all services:**

   ```bash
   make up
   ```

   Or directly with Docker Compose:

   ```bash
   docker-compose up --build
   ```

## Running Tests

```bash
pytest tests/test_discovery.py
```

Or use the Makefile:

```bash
make test
```

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `NATS_URL` | NATS server address | `nats://nats:4222` |
| `SIMULATED` | Run discovery with simulated hardware | `false` |

## Pre-commit Hooks

To run all hooks manually against the entire codebase:

```bash
pre-commit run --all-files
```

To skip hooks temporarily (not recommended):

```bash
git commit --no-verify -m "message"
```

## Neo4j

- Browser UI: http://localhost:7474
- Bolt endpoint: `localhost:7687`
- Default credentials: `neo4j` / `password`
