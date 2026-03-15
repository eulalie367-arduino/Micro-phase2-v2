"""
Built-in workflow templates for common Acropolis DAG patterns.
"""

from models import DAG, Task


def ci_pipeline(dag_id: str = "ci-pipeline") -> tuple[DAG, list[Task]]:
    """lint → unit-test → integration-test → docker-build → deploy (fan-out on tests)"""
    dag = DAG(id=dag_id, name="CI Pipeline", fail_fast=True)
    tasks = [
        Task(id="lint", dag_id=dag_id, name="Lint (flake8 + black)", priority=0, timeout=120),
        Task(id="unit-test", dag_id=dag_id, name="Unit Tests", priority=1, timeout=300,
             depends_on=["lint"]),
        Task(id="integration-test", dag_id=dag_id, name="Integration Tests", priority=1, timeout=600,
             depends_on=["lint"]),
        Task(id="docker-build", dag_id=dag_id, name="Docker Build (multi-arch)", priority=2, timeout=900,
             depends_on=["unit-test", "integration-test"]),
        Task(id="deploy", dag_id=dag_id, name="Deploy", priority=3, timeout=300,
             depends_on=["docker-build"]),
    ]
    return dag, tasks


def device_provisioning(dag_id: str = "device-provisioning",
                         device_ids: list[str] | None = None) -> tuple[DAG, list[Task]]:
    """discover → authenticate → provision → configure → verify (per device, parallel)"""
    device_ids = device_ids or [f"acropolis-esp32-{i:02d}" for i in range(1, 6)]
    dag = DAG(id=dag_id, name="Device Provisioning", fail_fast=False)
    tasks = [
        Task(id="discover", dag_id=dag_id, name="Hardware Discovery", priority=0, timeout=30),
    ]
    for did in device_ids:
        prefix = did.replace("-", "_")
        tasks.extend([
            Task(id=f"{prefix}_auth", dag_id=dag_id, name=f"Authenticate {did}",
                 priority=1, timeout=30, depends_on=["discover"],
                 metadata={"device_id": did}),
            Task(id=f"{prefix}_provision", dag_id=dag_id, name=f"Provision {did}",
                 priority=2, timeout=30, depends_on=[f"{prefix}_auth"],
                 metadata={"device_id": did}),
            Task(id=f"{prefix}_verify", dag_id=dag_id, name=f"Verify {did}",
                 priority=3, timeout=60, depends_on=[f"{prefix}_provision"],
                 metadata={"device_id": did}),
        ])
    return dag, tasks


def inference_pipeline(dag_id: str = "inference-pipeline") -> tuple[DAG, list[Task]]:
    """ingest → preprocess → inference(coral) + inference(jetson) → aggregate → publish"""
    dag = DAG(id=dag_id, name="Inference Pipeline", fail_fast=True)
    tasks = [
        Task(id="ingest", dag_id=dag_id, name="Ingest Data", priority=0, timeout=30),
        Task(id="preprocess", dag_id=dag_id, name="Preprocess", priority=1, timeout=60,
             depends_on=["ingest"]),
        Task(id="inference-coral", dag_id=dag_id, name="Coral TPU Inference", priority=2, timeout=120,
             depends_on=["preprocess"],
             resource_requirements={"tpu": 1}),
        Task(id="inference-jetson", dag_id=dag_id, name="Jetson GPU Inference", priority=2, timeout=120,
             depends_on=["preprocess"],
             resource_requirements={"gpu": 1}),
        Task(id="aggregate", dag_id=dag_id, name="Aggregate Results", priority=3, timeout=30,
             depends_on=["inference-coral", "inference-jetson"]),
        Task(id="publish", dag_id=dag_id, name="Publish Results", priority=4, timeout=15,
             depends_on=["aggregate"]),
    ]
    return dag, tasks


def worktree_test_runner(dag_id: str = "worktree-tests",
                          worktrees: list[dict] | None = None) -> tuple[DAG, list[Task]]:
    """Run pytest in each git worktree in parallel, then aggregate."""
    worktrees = worktrees or [
        {"name": "main", "path": "/mnt/c/Users/patrick/Documents/Micro"},
        {"name": "ci-orchestration", "path": "/mnt/c/Users/patrick/Documents/Micro-orchestrator"},
        {"name": "verification", "path": "/mnt/c/Users/patrick/Documents/Micro-test"},
    ]
    dag = DAG(id=dag_id, name="Worktree Test Runner", fail_fast=False)
    tasks = []
    test_ids = []
    for wt in worktrees:
        tid = f"test-{wt['name']}"
        test_ids.append(tid)
        tasks.append(Task(
            id=tid, dag_id=dag_id, name=f"pytest {wt['name']}",
            priority=0, timeout=120,
            metadata={"worktree_path": wt["path"], "branch": wt["name"],
                       "command": "python3 -m pytest tests/ --ignore=tests/benchmark -v"},
        ))
    tasks.append(Task(
        id="aggregate-results", dag_id=dag_id, name="Aggregate Test Results",
        priority=1, timeout=30, depends_on=test_ids,
    ))
    return dag, tasks


TEMPLATES = {
    "ci-pipeline": ci_pipeline,
    "device-provisioning": device_provisioning,
    "inference-pipeline": inference_pipeline,
    "worktree-tests": worktree_test_runner,
}
