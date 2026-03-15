#!/usr/bin/env python3
"""
ci-manager.py - CI Orchestration for Project Acropolis

Manages multi-worktree CI pipeline:
  1. Discovers git worktrees dynamically
  2. Validates Docker builds per worktree
  3. Runs pytest test suites per worktree
  4. Prints a results summary table
  5. Auto-creates PRs for worktrees where all tests pass
"""

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Optional


@dataclass
class WorktreeResult:
    """Results for a single worktree CI run."""
    path: str
    branch: str
    docker_ok: bool = False
    docker_output: str = ""
    tests_passed: int = 0
    tests_failed: int = 0
    tests_errors: int = 0
    test_exit_code: int = -1
    test_output: str = ""

    @property
    def tests_total(self) -> int:
        return self.tests_passed + self.tests_failed + self.tests_errors

    @property
    def all_tests_pass(self) -> bool:
        return self.test_exit_code == 0 and self.tests_total > 0

    @property
    def docker_status(self) -> str:
        return "PASS" if self.docker_ok else "FAIL"

    @property
    def test_status(self) -> str:
        if self.test_exit_code == -1:
            return "SKIP"
        return "PASS" if self.all_tests_pass else "FAIL"


def discover_worktrees() -> list[dict]:
    """Read worktrees dynamically from git worktree list --porcelain."""
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        print(f"ERROR: git worktree list failed: {result.stderr}", file=sys.stderr)
        sys.exit(1)

    worktrees = []
    current: dict = {}

    for line in result.stdout.splitlines():
        if line.startswith("worktree "):
            if current:
                worktrees.append(current)
            current = {"path": line.split(" ", 1)[1].strip()}
        elif line.startswith("branch "):
            # branch refs/heads/main -> main
            branch_ref = line.split(" ", 1)[1].strip()
            current["branch"] = branch_ref.replace("refs/heads/", "")
        elif line.strip() == "bare":
            current["bare"] = True
        elif line.strip() == "detached":
            current["branch"] = "(detached)"
        elif line.strip() == "" and current:
            worktrees.append(current)
            current = {}

    if current:
        worktrees.append(current)

    # Filter out bare repos
    return [w for w in worktrees if not w.get("bare")]


def check_docker_build(worktree_path: str) -> tuple[bool, str]:
    """Validate that docker-compose config is valid for the worktree."""
    compose_file = os.path.join(worktree_path, "docker-compose.yml")
    if not os.path.exists(compose_file):
        return False, "No docker-compose.yml found"

    result = subprocess.run(
        ["docker", "compose", "-f", compose_file, "config", "--quiet"],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=worktree_path,
    )

    if result.returncode == 0:
        return True, "Docker config valid"
    else:
        # Fallback to docker-compose (v1)
        result = subprocess.run(
            ["docker-compose", "-f", compose_file, "config", "--quiet"],
            capture_output=True,
            text=True,
            timeout=60,
            cwd=worktree_path,
        )
        if result.returncode == 0:
            return True, "Docker config valid"
        return False, result.stderr.strip()[:200]


def run_tests(worktree_path: str) -> tuple[int, str, int, int, int]:
    """
    Run pytest in the worktree directory.

    Returns: (exit_code, output, passed, failed, errors)
    """
    pytest_ini = os.path.join(worktree_path, "pytest.ini")
    tests_dir = os.path.join(worktree_path, "tests")

    if not os.path.isdir(tests_dir):
        return -1, "No tests/ directory found", 0, 0, 0

    cmd = [
        sys.executable, "-m", "pytest",
        "tests/",
        "--ignore=tests/benchmark",
        "-v",
        "--tb=short",
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=300,
        cwd=worktree_path,
    )

    output = result.stdout + "\n" + result.stderr

    # Parse pytest summary line: "X passed, Y failed, Z errors"
    passed = failed = errors = 0

    summary_match = re.search(
        r"(\d+)\s+passed", output
    )
    if summary_match:
        passed = int(summary_match.group(1))

    fail_match = re.search(r"(\d+)\s+failed", output)
    if fail_match:
        failed = int(fail_match.group(1))

    err_match = re.search(r"(\d+)\s+error", output)
    if err_match:
        errors = int(err_match.group(1))

    return result.returncode, output, passed, failed, errors


def print_results_table(results: list[WorktreeResult]) -> None:
    """Print an ASCII results table to stdout."""
    # Column headers
    headers = ["worktree", "branch", "docker_status", "test_status", "test_count"]

    # Calculate column widths
    rows = []
    for r in results:
        test_count = f"{r.tests_passed}P/{r.tests_failed}F/{r.tests_errors}E"
        rows.append([
            os.path.basename(r.path) or r.path,
            r.branch,
            r.docker_status,
            r.test_status,
            test_count,
        ])

    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(cell))

    # Build separator and format string
    sep = "+-" + "-+-".join("-" * w for w in col_widths) + "-+"
    fmt = "| " + " | ".join(f"{{:<{w}}}" for w in col_widths) + " |"

    print()
    print("=" * len(sep))
    print("  CI RESULTS SUMMARY")
    print("=" * len(sep))
    print(sep)
    print(fmt.format(*headers))
    print(sep)
    for row in rows:
        print(fmt.format(*row))
    print(sep)
    print()


def create_pr(worktree_path: str, branch: str, result: WorktreeResult) -> Optional[str]:
    """Create a GitHub PR for a passing worktree branch."""
    title = f"CI pass: merge {branch} to main"
    body_lines = [
        f"## CI Results for `{branch}`",
        "",
        f"- **Docker validation**: {result.docker_status}",
        f"- **Tests passed**: {result.tests_passed}",
        f"- **Tests failed**: {result.tests_failed}",
        f"- **Tests errors**: {result.tests_errors}",
        "",
        "All tests passed. Auto-generated by `ci-manager.py`.",
    ]
    body = "\n".join(body_lines)

    # Check if a PR already exists for this branch
    check_result = subprocess.run(
        ["gh", "pr", "list", "--head", branch, "--json", "number", "--limit", "1"],
        capture_output=True,
        text=True,
        timeout=30,
        cwd=worktree_path,
    )
    if check_result.returncode == 0 and check_result.stdout.strip() not in ("", "[]"):
        print(f"  PR already exists for branch '{branch}', skipping creation.")
        return None

    pr_result = subprocess.run(
        [
            "gh", "pr", "create",
            "--title", title,
            "--body", body,
            "--base", "main",
            "--head", branch,
        ],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=worktree_path,
    )

    if pr_result.returncode == 0:
        pr_url = pr_result.stdout.strip()
        print(f"  PR created: {pr_url}")
        return pr_url
    else:
        print(f"  PR creation failed: {pr_result.stderr.strip()[:200]}")
        return None


def main():
    parser = argparse.ArgumentParser(
        description="CI Manager - Multi-worktree CI pipeline for Project Acropolis"
    )
    parser.add_argument(
        "--skip-docker",
        action="store_true",
        help="Skip Docker validation checks",
    )
    parser.add_argument(
        "--skip-pr",
        action="store_true",
        help="Skip automatic PR creation for passing worktrees",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without executing tests or creating PRs",
    )
    args = parser.parse_args()

    print("CI Manager - Project Acropolis")
    print("-" * 40)

    # Step 1: Discover worktrees
    print("\n[1/4] Discovering worktrees...")
    worktrees = discover_worktrees()

    if not worktrees:
        print("ERROR: No worktrees found.", file=sys.stderr)
        sys.exit(1)

    for wt in worktrees:
        print(f"  Found: {wt['path']} [{wt.get('branch', '(unknown)')}]")

    if args.dry_run:
        print("\n[DRY RUN] Would process the above worktrees. Exiting.")
        sys.exit(0)

    results: list[WorktreeResult] = []

    for wt in worktrees:
        path = wt["path"]
        branch = wt.get("branch", "(unknown)")
        print(f"\n{'=' * 60}")
        print(f"Processing: {path} [{branch}]")
        print(f"{'=' * 60}")

        result = WorktreeResult(path=path, branch=branch)

        # Step 2: Docker validation
        if not args.skip_docker:
            print("\n[2/4] Checking Docker configuration...")
            docker_ok, docker_output = check_docker_build(path)
            result.docker_ok = docker_ok
            result.docker_output = docker_output
            print(f"  Docker: {'PASS' if docker_ok else 'FAIL'} - {docker_output}")

            if not docker_ok:
                print("  Skipping tests due to Docker failure.")
                results.append(result)
                continue
        else:
            result.docker_ok = True
            result.docker_output = "Skipped"
            print("\n[2/4] Docker check skipped.")

        # Step 3: Run tests
        print("\n[3/4] Running pytest...")
        exit_code, test_output, passed, failed, errors = run_tests(path)
        result.test_exit_code = exit_code
        result.test_output = test_output
        result.tests_passed = passed
        result.tests_failed = failed
        result.tests_errors = errors

        if exit_code == -1:
            print("  Tests: SKIP - No tests directory found")
        elif exit_code == 0:
            print(f"  Tests: PASS ({passed} passed)")
        else:
            print(f"  Tests: FAIL ({passed} passed, {failed} failed, {errors} errors)")

        results.append(result)

    # Step 4: Print results table
    print_results_table(results)

    # Step 5: Create PRs for passing non-main worktrees
    if not args.skip_pr:
        print("[4/4] Creating PRs for passing worktrees...")
        pr_count = 0
        for r in results:
            if r.all_tests_pass and r.docker_ok and r.branch not in ("main", "(detached)", "(unknown)"):
                print(f"\n  Creating PR for '{r.branch}'...")
                pr_url = create_pr(r.path, r.branch, r)
                if pr_url:
                    pr_count += 1
            elif r.branch in ("main", "(detached)", "(unknown)"):
                pass  # Skip main/detached
            else:
                print(f"  Skipping PR for '{r.branch}' (tests did not all pass)")
        if pr_count == 0:
            print("  No PRs created.")
    else:
        print("[4/4] PR creation skipped.")

    # Overall exit code
    all_pass = all(r.docker_ok and r.all_tests_pass for r in results)
    if all_pass:
        print("\nOVERALL: ALL WORKTREES PASSED")
        sys.exit(0)
    else:
        print("\nOVERALL: SOME WORKTREES FAILED")
        sys.exit(1)


if __name__ == "__main__":
    main()
