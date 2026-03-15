"""
GitHub Actions bridge — generate .github/workflows YAML from a DAG definition.
"""

from __future__ import annotations

import yaml

from graph import TaskGraph
from models import Task


def dag_to_workflow(graph: TaskGraph, dag_id: str, trigger: str = "pull_request") -> str:
    """
    Convert a DAG into a GitHub Actions workflow YAML string.
    Each task becomes a job. Dependencies map to `needs:`.
    Task metadata can override: runs-on, python-version, commands.
    """
    dag = graph.get_dag(dag_id)
    tasks = graph.get_tasks_by_dag(dag_id)
    topo = graph.topological_sort(dag_id)
    task_map = {t.id: t for t in tasks}

    jobs = {}
    for tid in topo:
        task = task_map[tid]
        job_id = tid.replace("-", "_").replace(".", "_")
        job: dict = {
            "name": task.name,
            "runs-on": task.metadata.get("runs_on", "ubuntu-latest"),
        }
        if task.depends_on:
            job["needs"] = [d.replace("-", "_").replace(".", "_") for d in task.depends_on]
        if task.timeout:
            job["timeout-minutes"] = max(1, task.timeout // 60)

        steps = [{"name": "Checkout", "uses": "actions/checkout@v4"}]

        if task.metadata.get("python_version"):
            steps.append({
                "name": "Set up Python",
                "uses": "actions/setup-python@v5",
                "with": {"python-version": task.metadata["python_version"], "cache": "pip"},
            })

        if task.metadata.get("install"):
            steps.append({"name": "Install dependencies", "run": task.metadata["install"]})

        command = task.metadata.get("command", f"echo 'Running {task.name}'")
        env = task.metadata.get("env", {})
        run_step: dict = {"name": f"Run: {task.name}", "run": command}
        if env:
            run_step["env"] = env
        steps.append(run_step)

        job["steps"] = steps
        jobs[job_id] = job

    workflow = {
        "name": dag.name if dag else dag_id,
        "on": {trigger: {"branches": ["main"]}},
        "jobs": jobs,
    }
    return yaml.dump(workflow, default_flow_style=False, sort_keys=False)


def write_workflow(graph: TaskGraph, dag_id: str, output_path: str,
                   trigger: str = "pull_request"):
    content = dag_to_workflow(graph, dag_id, trigger=trigger)
    with open(output_path, "w") as f:
        f.write(content)
    return output_path
