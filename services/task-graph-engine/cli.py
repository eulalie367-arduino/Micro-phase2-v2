"""
Task Graph Engine CLI

Usage:
  python -m services.task-graph-engine.cli create <spec.json>
  python -m services.task-graph-engine.cli run <dag_id>
  python -m services.task-graph-engine.cli status <dag_id>
  python -m services.task-graph-engine.cli export <dag_id>
  python -m services.task-graph-engine.cli template <name> [--run]
  python -m services.task-graph-engine.cli worktree-ci [--run]
  python -m services.task-graph-engine.cli gh-actions <dag_id> <output_path>
"""

import json
import os
import sys

import click

from graph import TaskGraph
from templates import TEMPLATES
from atlas import ATLAS_TEMPLATES


def _graph():
    return TaskGraph(
        uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        user=os.getenv("NEO4J_USER", "neo4j"),
        password=os.getenv("NEO4J_PASSWORD", "password"),
    )


@click.group()
def cli():
    """Task Graph Engine — DAG-based task orchestration for Project Acropolis."""
    pass


@cli.command("create")
@click.argument("spec_file", type=click.Path(exists=True))
def create_cmd(spec_file):
    """Create a DAG from a JSON spec file."""
    from models import DAG, Task
    data = json.loads(open(spec_file).read())
    graph = _graph()
    try:
        dag = DAG(**data["dag"])
        graph.create_dag(dag)
        tasks = [Task(**t) for t in data["tasks"]]
        graph.create_tasks(tasks)
        click.echo(f"Created DAG '{dag.id}' with {len(tasks)} tasks.")
    finally:
        graph.close()


@cli.command("status")
@click.argument("dag_id")
def status_cmd(dag_id):
    """Show DAG progress."""
    graph = _graph()
    try:
        progress = graph.get_progress(dag_id)
        tasks = graph.get_tasks_by_dag(dag_id)
    finally:
        graph.close()

    click.echo(f"\nDAG: {dag_id}")
    click.echo("=" * 50)
    click.echo(f"  Total     : {progress.total}")
    click.echo(f"  Completed : {progress.completed}")
    click.echo(f"  Running   : {progress.running}")
    click.echo(f"  Pending   : {progress.pending}")
    click.echo(f"  Failed    : {progress.failed}")
    click.echo(f"  Cancelled : {progress.cancelled}")
    click.echo(f"  Progress  : {progress.percent_complete}%")
    click.echo()

    icons = {"pending": "[ ]", "queued": "[~]", "running": "[>]",
             "completed": "[+]", "failed": "[X]", "timed_out": "[!]",
             "cancelled": "[-]", "skipped": "[.]"}
    for t in tasks:
        s = t.status if isinstance(t.status, str) else t.status.value
        icon = icons.get(s, "[ ]")
        deps = f" (deps: {', '.join(t.depends_on)})" if t.depends_on else ""
        click.echo(f"  {icon} {t.id:30s} {s:12s}{deps}")


@cli.command("export")
@click.argument("dag_id")
@click.option("--output", "-o", default=None, help="Output file (default: stdout)")
def export_cmd(dag_id, output):
    """Export a DAG as JSON."""
    graph = _graph()
    try:
        data = graph.export_dag(dag_id)
    finally:
        graph.close()

    text = json.dumps(data, indent=2, default=str)
    if output:
        with open(output, "w") as f:
            f.write(text)
        click.echo(f"Exported to {output}")
    else:
        click.echo(text)


@cli.command("template")
@click.argument("name", type=click.Choice(list(TEMPLATES.keys()) + list(ATLAS_TEMPLATES.keys())))
@click.option("--seed", is_flag=True, help="Seed the DAG into Neo4j")
def template_cmd(name, seed):
    """Generate a DAG from a built-in template."""
    factory = TEMPLATES.get(name) or ATLAS_TEMPLATES.get(name)
    dag, tasks = factory()

    if seed:
        graph = _graph()
        try:
            graph.create_dag(dag)
            graph.create_tasks(tasks)
            click.echo(f"Seeded '{dag.id}' ({len(tasks)} tasks) into Neo4j.")
        finally:
            graph.close()
    else:
        click.echo(f"DAG: {dag.id} ({dag.name})")
        click.echo(f"Tasks: {len(tasks)}")
        for t in tasks:
            deps = f" → [{', '.join(t.depends_on)}]" if t.depends_on else ""
            click.echo(f"  [{t.priority}] {t.id:30s} {t.name}{deps}")


@cli.command("worktree-ci")
@click.option("--seed", is_flag=True, help="Seed into Neo4j")
def worktree_ci_cmd(seed):
    """Generate a CI DAG from current git worktrees."""
    from atlas import worktree_ci_dag
    dag, tasks = worktree_ci_dag()

    if seed:
        graph = _graph()
        try:
            graph.create_dag(dag)
            graph.create_tasks(tasks)
            click.echo(f"Seeded '{dag.id}' ({len(tasks)} tasks) into Neo4j.")
        finally:
            graph.close()
    else:
        click.echo(f"DAG: {dag.id} ({dag.name})")
        for t in tasks:
            deps = f" → [{', '.join(t.depends_on)}]" if t.depends_on else ""
            click.echo(f"  [{t.priority}] {t.id:30s} {t.name}{deps}")


@cli.command("gh-actions")
@click.argument("dag_id")
@click.argument("output_path")
def gh_actions_cmd(dag_id, output_path):
    """Generate a GitHub Actions workflow YAML from a seeded DAG."""
    from gh_actions import write_workflow
    graph = _graph()
    try:
        path = write_workflow(graph, dag_id, output_path)
        click.echo(f"Workflow written to {path}")
    finally:
        graph.close()


if __name__ == "__main__":
    cli()
