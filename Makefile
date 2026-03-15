# Project Acropolis - Development Makefile
# ============================================

.PHONY: help test test-integration test-coverage lint format build up down logs clean

# Default target - show help
help:
	@echo "Project Acropolis - Available targets:"
	@echo ""
	@echo "  make test              - Run all unit tests"
	@echo "  make test-integration  - Run integration tests (requires Docker)"
	@echo "  make test-coverage     - Run tests with coverage report"
	@echo "  make lint              - Check code style (flake8 + black)"
	@echo "  make format            - Format code with black"
	@echo "  make build             - Build all Docker containers"
	@echo "  make up                - Start all services in background"
	@echo "  make down              - Stop all services"
	@echo "  make logs              - Follow logs from all services"
	@echo "  make clean             - Remove Python cache files"
	@echo ""

# Run unit tests (excludes benchmark directory)
test:
	pytest tests/ --ignore=tests/benchmark -v

# Run integration tests with Docker services
test-integration:
	@echo "Starting integration test environment..."
	SIMULATED=true docker-compose up -d
	@echo "Waiting 15 seconds for services to initialize..."
	sleep 15
	pytest tests/test_discovery.py -v || (docker-compose down && exit 1)
	docker-compose down
	@echo "Integration tests complete"

# Run tests with coverage report
test-coverage:
	pytest tests/ --ignore=tests/benchmark --cov=services --cov-report=html --cov-report=term -v
	@echo ""
	@echo "Coverage report generated in htmlcov/index.html"

# Lint code (flake8 + black check)
lint:
	@echo "Running flake8..."
	flake8 services/ tests/ --max-line-length=100 --exclude=__pycache__,*.pyc,.pytest_cache,ref
	@echo "Running black --check..."
	black services/ tests/ --check --line-length=100
	@echo "✓ Linting passed"

# Format code with black
format:
	black services/ tests/ --line-length=100
	@echo "✓ Code formatted"

# Build Docker containers
build:
	docker-compose build

# Start all services in background
up:
	docker-compose up -d

# Stop all services
down:
	docker-compose down

# Follow logs from all services
logs:
	docker-compose logs -f

# Clean Python cache and test artifacts
clean:
	@echo "Cleaning Python cache files..."
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	rm -rf htmlcov/ .coverage 2>/dev/null || true
	@echo "✓ Clean complete"
