# Project Acropolis: A Distributed AI Mesh

![Unit Tests](https://github.com/USERNAME/REPO/actions/workflows/unit-tests.yml/badge.svg)
![Integration Tests](https://github.com/USERNAME/REPO/actions/workflows/integration-tests.yml/badge.svg)
![Lint](https://github.com/USERNAME/REPO/actions/workflows/lint.yml/badge.svg)
![Docker Build](https://github.com/USERNAME/REPO/actions/workflows/docker-build.yml/badge.svg)
![CI Orchestrator](https://github.com/USERNAME/REPO/actions/workflows/test-all-worktrees.yml/badge.svg)

## 1. Vision

Project Acropolis is a resilient, secure, and scalable ecosystem for distributed AI at the edge. It combines a fleet of low-power microcontrollers with powerful Single Board Computers (SBCs) to perform real-time data collection, parallel inference, and on-device reinforcement learning.

The architecture is designed using a "clean," identity-first, and zero-trust approach, making it suitable for both rapid prototyping and production deployment.

## 2. Core Technologies

*   **Edge Fleet:** ESP32 Microcontrollers with ATECC608B Crypto Co-processors.
*   **AI Hardware:** NVIDIA Jetson, Orange Pi, Google Coral Accelerators.
*   **Messaging Bus:** NATS.io with an MQTT bridge.
*   **Containerization:** Docker.
*   **Development:** VS Code with Remote Development & PlatformIO.
*   **Authentication:** JWTs based on a Hardware Root of Trust.

## 3. Development

### Quick Start

```bash
# Clone the repository
git clone https://github.com/USERNAME/REPO.git
cd REPO

# Install Python dependencies
pip install -r requirements-dev.txt

# Install pre-commit hooks
pre-commit install

# Start all services (NATS hub/spoke, discovery, system-graph, Neo4j)
make up

# Run unit tests
make test

# Run integration tests (requires Docker)
make test-integration

# Lint and format checks
make lint

# Format code with black
make format
```

### Environment Variables

| Variable | Description | Default |
|---|---|---|
| `NATS_URL` | NATS server address | `nats://nats:4222` |
| `SIMULATED` | Run discovery with simulated hardware | `false` |
| `JWT_SECRET` | Secret key for JWT signing | *(required for auth-service)* |

### Makefile Targets

Run `make help` to see all available targets:

- `make test` — Run all unit tests
- `make test-integration` — Run integration tests (requires Docker)
- `make test-coverage` — Run tests with coverage report
- `make lint` — Check code style (flake8 + black)
- `make format` — Format code with black
- `make build` — Build all Docker containers
- `make up` — Start all services in background
- `make down` — Stop all services
- `make logs` — Follow logs from all services
- `make clean` — Remove Python cache files

## 4. CI/CD

### Workflow Orchestration

The CI pipeline is managed by the **CI Orchestrator** workflow (`.github/workflows/test-all-worktrees.yml`), which coordinates all individual workflows into a single pipeline with proper dependency ordering:

```
┌──────────┐     ┌──────────────┐
│   Lint   │     │  Unit Tests  │
└────┬─────┘     └──────┬───────┘
     │                  │
     │           ┌──────▼─────────────┐     ┌───────────────┐
     │           │ Integration Tests  │     │  Docker Build │
     │           └──────┬─────────────┘     └──────┬────────┘
     │                  │                          │
     └──────────┬───────┴──────────────────────────┘
                │
         ┌──────▼──────┐
         │  CI Summary │
         └─────────────┘
```

**Job dependencies:**
- **Lint** and **Unit Tests** run in parallel (no dependencies)
- **Integration Tests** waits for Unit Tests to pass
- **Docker Build** runs in parallel (multi-arch: amd64 + arm64)
- **CI Summary** aggregates all results into a pass/fail table in the GitHub Actions job summary

**Triggers:**
- Push or PR to `main`
- Daily schedule at 2:00 AM UTC
- Manual dispatch via GitHub UI (`workflow_dispatch`)

### AutoForge Execution Model

Development is accelerated using the **AutoForge** agent orchestrator, which manages parallel agent sessions (worktrees) to implement features concurrently. Each agent works in an isolated git worktree and marks features as passing after verification. The CI Orchestrator validates the combined result.

## 5. Project Documentation

| Document | Purpose |
|---|---|
| **[plan.md](plan.md)** | The high-level project plan with phases and milestones. **Start here.** |
| **[BOM.md](BOM.md)** | The complete Bill of Materials for all required hardware. |
| **[NETWORK.md](NETWORK.md)** | Details on the network architecture, IP ranges, and required ports. |
| **[SECURITY.md](SECURITY.md)** | The security architecture, covering device identity and authentication. |
| **[DEVELOPMENT.md](DEVELOPMENT.md)** | Guide for setting up the optimal remote development environment. |
| **[gemini.md](gemini.md)** | The core technical bible for integrating Google's AI models and services. |
| **[claude.md](claude.md)** | A guide for integrating Anthropic's Claude models into the ecosystem. |
