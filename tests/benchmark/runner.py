"""
Claude vs Gemini benchmark runner — Project Acropolis.

Usage:
    python -m tests.benchmark.runner [--tasks TASK_ID,...] [--rounds N] [--model-gemini MODEL]

Environment variables required:
    ANTHROPIC_API_KEY   — for Claude (model + judge)
    GEMINI_API_KEY      — for Gemini

Results saved to tests/benchmark/results/<timestamp>.json
"""

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import anthropic
import google.generativeai as genai

from tests.benchmark.judge import score_round
from tests.benchmark.tasks import TASKS

# ── Model identifiers ─────────────────────────────────────────────────────────
CLAUDE_MODEL = "claude-sonnet-4-6"
GEMINI_MODEL_DEFAULT = "gemini-2.0-flash"

RESULTS_DIR = Path(__file__).parent / "results"

# ── Colour helpers ────────────────────────────────────────────────────────────
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
BOLD = "\033[1m"
RESET = "\033[0m"


def _c(text: str, colour: str) -> str:
    if sys.stdout.isatty():
        return f"{colour}{text}{RESET}"
    return text


# ── Model callers ─────────────────────────────────────────────────────────────
def call_claude(prompt: str, model: str = CLAUDE_MODEL) -> str:
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=model,
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}]
    )
    return msg.content[0].text.strip()


def call_gemini(prompt: str, model: str = GEMINI_MODEL_DEFAULT) -> str:
    genai.configure(api_key=os.environ["GEMINI_API_KEY"])
    m = genai.GenerativeModel(model)
    response = m.generate_content(prompt)
    return response.text.strip()


# ── Winner logic ──────────────────────────────────────────────────────────────
def _determine_task_winner(rounds_data: list, label_a: str, label_b: str) -> dict:
    """
    Given N rounds of judge results, determine the definitive winner.
    Strategy:
      - Count round wins for each model
      - If one model wins majority of rounds → winner
      - If tied on round wins → compare cumulative total scores
      - If still tied → "tie"
    """
    wins_a, wins_b, ties = 0, 0, 0
    total_a, total_b = 0, 0

    for r in rounds_data:
        w = r["verdict"]["winner"]
        sa = r["verdict"]["scores"].get(label_a, {}).get("total", 0)
        sb = r["verdict"]["scores"].get(label_b, {}).get("total", 0)
        total_a += sa
        total_b += sb
        if w == label_a:
            wins_a += 1
        elif w == label_b:
            wins_b += 1
        else:
            ties += 1

    if wins_a > wins_b:
        winner = label_a
    elif wins_b > wins_a:
        winner = label_b
    elif total_a > total_b:
        winner = label_a
    elif total_b > total_a:
        winner = label_b
    else:
        winner = "tie"

    return {
        "winner": winner,
        "round_wins": {label_a: wins_a, label_b: wins_b, "tie": ties},
        "cumulative_scores": {label_a: total_a, label_b: total_b},
    }


# ── Progress display ──────────────────────────────────────────────────────────
def _print_round_result(task: dict, round_num: int, verdict: dict,
                        label_a: str, label_b: str):
    w = verdict["winner"]
    sa = verdict["scores"].get(label_a, {}).get("total", "?")
    sb = verdict["scores"].get(label_b, {}).get("total", "?")
    win_colour = GREEN if w == label_a else RED if w == label_b else YELLOW
    print(
        f"  Round {round_num}: {_c(label_a, CYAN)} {sa}pt  vs  "
        f"{_c(label_b, CYAN)} {sb}pt  →  {_c(w.upper(), win_colour)}"
    )
    print(f"  Reason: {verdict['reasoning']}")


def _print_task_summary(task: dict, summary: dict, label_a: str, label_b: str):
    w = summary["winner"]
    colour = GREEN if w == label_a else RED if w == label_b else YELLOW
    rw = summary["round_wins"]
    cs = summary["cumulative_scores"]
    print(
        f"\n{_c('TASK WINNER', BOLD)}: {_c(w, colour)}"
        f"  (rounds: {label_a} {rw[label_a]}-{rw[label_b]} {label_b},"
        f" total pts: {label_a} {cs[label_a]} vs {label_b} {cs[label_b]})"
    )


# ── Main runner ───────────────────────────────────────────────────────────────
def run_benchmark(task_ids: list = None, rounds_override: int = None,
                  gemini_model: str = GEMINI_MODEL_DEFAULT):

    label_a = "Claude"
    label_b = "Gemini"

    tasks = TASKS if not task_ids else [t for t in TASKS if t["id"] in task_ids]
    if not tasks:
        print(f"No tasks matched: {task_ids}")
        sys.exit(1)

    all_results = {
        "run_at": datetime.utcnow().isoformat() + "Z",
        "claude_model": CLAUDE_MODEL,
        "gemini_model": gemini_model,
        "tasks": {}
    }

    leaderboard = {label_a: 0, label_b: 0, "tie": 0}

    print(f"\n{_c('═' * 60, BOLD)}")
    print(f"{_c('  Claude vs Gemini — Project Acropolis Benchmark', BOLD)}")
    print(f"  Claude : {CLAUDE_MODEL}")
    print(f"  Gemini : {gemini_model}")
    print(f"  Tasks  : {len(tasks)}")
    print(f"{_c('═' * 60, BOLD)}\n")

    for task in tasks:
        n_rounds = rounds_override or task["rounds"]
        print(f"{_c('━' * 60, CYAN)}")
        print(f"{_c(f'  TASK: {task[\"name\"]}', BOLD)}  [{task['category']}]  ({n_rounds} rounds)")
        print(f"{_c('━' * 60, CYAN)}")

        rounds_data = []

        for r in range(1, n_rounds + 1):
            print(f"\n  Calling models for round {r}/{n_rounds}...")

            t0 = time.time()
            try:
                response_claude = call_claude(task["prompt"])
            except Exception as e:
                print(f"  {_c('Claude ERROR', RED)}: {e}")
                response_claude = f"ERROR: {e}"

            try:
                response_gemini = call_gemini(task["prompt"], model=gemini_model)
            except Exception as e:
                print(f"  {_c('Gemini ERROR', RED)}: {e}")
                response_gemini = f"ERROR: {e}"

            elapsed = time.time() - t0
            print(f"  Responses received in {elapsed:.1f}s. Judging...")

            try:
                verdict = score_round(
                    task=task,
                    prompt=task["prompt"],
                    response_a=response_claude,
                    response_b=response_gemini,
                    label_a=label_a,
                    label_b=label_b
                )
            except Exception as e:
                print(f"  {_c('Judge ERROR', RED)}: {e}")
                verdict = {
                    "winner": "tie",
                    "scores": {label_a: {"total": 0}, label_b: {"total": 0}},
                    "reasoning": f"Judge failed: {e}"
                }

            rounds_data.append({
                "round": r,
                "responses": {label_a: response_claude, label_b: response_gemini},
                "verdict": verdict
            })

            _print_round_result(task, r, verdict, label_a, label_b)

        summary = _determine_task_winner(rounds_data, label_a, label_b)
        _print_task_summary(task, summary, label_a, label_b)

        leaderboard[summary["winner"]] += 1

        all_results["tasks"][task["id"]] = {
            "name": task["name"],
            "category": task["category"],
            "rounds": rounds_data,
            "summary": summary
        }

    # ── Final leaderboard ─────────────────────────────────────────────────────
    print(f"\n{_c('═' * 60, BOLD)}")
    print(f"{_c('  FINAL LEADERBOARD', BOLD)}")
    print(f"{_c('═' * 60, BOLD)}")

    total_tasks = len(tasks)
    for label, wins in [(label_a, leaderboard[label_a]), (label_b, leaderboard[label_b])]:
        bar = "█" * wins + "░" * (total_tasks - wins)
        colour = GREEN if wins == max(leaderboard[label_a], leaderboard[label_b]) else RED
        print(f"  {_c(label, colour):20s} {bar}  {wins}/{total_tasks} tasks")

    if leaderboard["tie"] > 0:
        print(f"  {'Tied':20s} {'░' * leaderboard['tie']}  {leaderboard['tie']}/{total_tasks} tasks")

    if leaderboard[label_a] > leaderboard[label_b]:
        overall = label_a
    elif leaderboard[label_b] > leaderboard[label_a]:
        overall = label_b
    else:
        overall = "TIE"

    print(f"\n  {_c('OVERALL WINNER', BOLD)}: {_c(overall, GREEN)}")

    all_results["leaderboard"] = leaderboard
    all_results["overall_winner"] = overall

    # ── Save results ──────────────────────────────────────────────────────────
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    out_path = RESULTS_DIR / f"benchmark_{ts}.json"
    out_path.write_text(json.dumps(all_results, indent=2))
    print(f"\n  Results saved to {out_path}\n")

    return all_results


# ── CLI ───────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Claude vs Gemini benchmark")
    parser.add_argument(
        "--tasks", type=str, default=None,
        help="Comma-separated task IDs to run (default: all). "
             "IDs: code_gen_auth, debugging, architecture_rl, security_review, "
             "long_context_resilience, instruction_following, documentation, conciseness"
    )
    parser.add_argument(
        "--rounds", type=int, default=None,
        help="Override round count for all tasks (default: per-task setting)"
    )
    parser.add_argument(
        "--model-gemini", type=str, default=GEMINI_MODEL_DEFAULT,
        help=f"Gemini model to use (default: {GEMINI_MODEL_DEFAULT})"
    )

    args = parser.parse_args()
    task_ids = [t.strip() for t in args.tasks.split(",")] if args.tasks else None

    # Validate env
    missing = [k for k in ["ANTHROPIC_API_KEY", "GEMINI_API_KEY"] if not os.getenv(k)]
    if missing:
        print(f"Missing environment variables: {', '.join(missing)}")
        sys.exit(1)

    run_benchmark(task_ids=task_ids, rounds_override=args.rounds, gemini_model=args.model_gemini)


if __name__ == "__main__":
    main()
