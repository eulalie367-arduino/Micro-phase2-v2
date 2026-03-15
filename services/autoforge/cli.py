"""
AutoForge CLI — command-line interface for autoforge-v2.

Usage:
  autoforge init <spec_file>      parse spec, create features in Neo4j
  autoforge status                show feature stats from Neo4j
  autoforge run [--workers N]     start orchestrator + N workers
  autoforge reset                 clear all Feature nodes (caution)
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

import click
from dotenv import load_dotenv

load_dotenv()

# Logging default: INFO
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("autoforge.cli")


def _graph_from_env():
    from .graph import FeatureGraph
    return FeatureGraph(
        uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        user=os.getenv("NEO4J_USER", "neo4j"),
        password=os.getenv("NEO4J_PASSWORD", "password"),
    )


@click.group()
def cli():
    """AutoForge-v2 — distributed autonomous coding agent."""
    pass


# ------------------------------------------------------------------
# autoforge init
# ------------------------------------------------------------------

@cli.command()
@click.argument("spec_file", type=click.Path(exists=True, readable=True))
@click.option(
    "--api-key",
    envvar="ANTHROPIC_API_KEY",
    default=None,
    help="Anthropic API key (or set ANTHROPIC_API_KEY env var).",
)
def init(spec_file: str, api_key: str | None):
    """Parse SPEC_FILE and seed features into Neo4j."""
    from .spec_parser import generate_features_from_spec, parse_spec
    from .engine import TaskGraphEngine

    spec_text = Path(spec_file).read_text(encoding="utf-8")
    click.echo(f"Parsing spec from {spec_file} ...")
    spec = parse_spec(spec_text)
    click.echo(f"  Project : {spec['name']}")
    click.echo(f"  Categories : {', '.join(spec['features'].keys()) or 'none detected'}")

    resolved_api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
    if not resolved_api_key:
        click.echo(
            "Warning: ANTHROPIC_API_KEY not set. Using local feature derivation.",
            err=True,
        )

    click.echo("Generating features (Claude or local fallback) ...")
    features = generate_features_from_spec(spec, api_key=resolved_api_key)
    click.echo(f"  Generated {len(features)} features")

    if not features:
        click.echo("No features generated — check your spec file.", err=True)
        sys.exit(1)

    # Validate the graph before seeding
    try:
        engine = TaskGraphEngine(features)
        engine.validate()
        click.echo("  Graph validation passed.")
    except ValueError as e:
        click.echo(f"Error: Graph validation failed: {e}", err=True)
        sys.exit(1)

    graph = _graph_from_env()
    try:
        graph.create_features(features)
        click.echo(f"Seeded {len(features)} features into Neo4j.")
        for f in features:
            deps = ", ".join(f.depends_on) if f.depends_on else "none"
            click.echo(f"  [{f.priority:2d}] {f.id:40s} deps={deps}")
    finally:
        graph.close()


# ------------------------------------------------------------------
# autoforge status
# ------------------------------------------------------------------

@cli.command()
def status():
    """Show feature stats from Neo4j."""
    graph = _graph_from_env()
    try:
        stats = graph.get_stats()
        features = graph.get_all_features()
    finally:
        graph.close()

    click.echo("\nAutoForge Feature Status")
    click.echo("=" * 40)
    click.echo(f"  Total       : {stats.total}")
    click.echo(f"  Pending     : {stats.pending}")
    click.echo(f"  In Progress : {stats.in_progress}")
    click.echo(f"  Passing     : {stats.passing}")
    click.echo(f"  Failing     : {stats.failing}")
    click.echo(f"  Skipped     : {stats.skipped}")
    click.echo()

    if features:
        click.echo("Features:")
        for f in features:
            icon = {
                "pending": "[ ]",
                "in_progress": "[>]",
                "passing": "[✓]",
                "failing": "[✗]",
                "skipped": "[-]",
            }.get(f.status.value, "[ ]")
            click.echo(f"  {icon} {f.id:40s} {f.status.value}")


# ------------------------------------------------------------------
# autoforge viz
# ------------------------------------------------------------------

@cli.command()
def viz():
    """Generate a Mermaid diagram of the current feature graph."""
    from .engine import TaskGraphEngine
    graph = _graph_from_env()
    try:
        features = graph.get_all_features()
        # Note: Feature objects from graph don't have depends_on populated in the node
        # We need to fetch relationships or use the engine to build them if we had them.
        # Actually, FeatureGraph._record_to_feature doesn't populate depends_on.
        # Let's fix that in graph.py first.
        engine = TaskGraphEngine(features)
        click.echo("\nMermaid Diagram:")
        click.echo("----------------")
        click.echo(engine.get_mermaid_graph())
        click.echo("----------------")
    finally:
        graph.close()


# ------------------------------------------------------------------
# autoforge run
# ------------------------------------------------------------------

@cli.command()
@click.option(
    "--workers",
    "-n",
    default=1,
    show_default=True,
    help="Number of worker processes to start.",
)
@click.option(
    "--api-key",
    envvar="ANTHROPIC_API_KEY",
    default=None,
    help="Anthropic API key.",
)
def run(workers: int, api_key: str | None):
    """Start orchestrator + N workers."""
    from .orchestrator import AutoForgeOrchestrator
    from .worker import AutoForgeWorker

    nats_url = os.getenv("NATS_URL", "nats://localhost:4222")
    neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    neo4j_user = os.getenv("NEO4J_USER", "neo4j")
    neo4j_password = os.getenv("NEO4J_PASSWORD", "password")
    resolved_api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")

    click.echo(f"Starting orchestrator + {workers} worker(s) ...")
    click.echo(f"  NATS   : {nats_url}")
    click.echo(f"  Neo4j  : {neo4j_uri}")

    async def _run_all():
        orch = AutoForgeOrchestrator(nats_url, neo4j_uri, neo4j_user, neo4j_password)
        worker_tasks = [
            AutoForgeWorker(nats_url, resolved_api_key, worker_id=f"worker-{i}")
            for i in range(workers)
        ]

        tasks = [asyncio.create_task(orch.run())]
        for w in worker_tasks:
            tasks.append(asyncio.create_task(w.run()))

        try:
            await asyncio.gather(*tasks)
        except KeyboardInterrupt:
            click.echo("\nShutting down ...")
            for t in tasks:
                t.cancel()

    asyncio.run(_run_all())


# ------------------------------------------------------------------
# autoforge reset
# ------------------------------------------------------------------

@cli.command()
@click.confirmation_option(prompt="This will delete ALL Feature nodes. Are you sure?")
def reset():
    """Delete all Feature nodes from Neo4j."""
    graph = _graph_from_env()
    try:
        graph.delete_all_features()
        click.echo("All Feature nodes deleted.")
    finally:
        graph.close()


if __name__ == "__main__":
    cli()
