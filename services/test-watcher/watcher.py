"""
Acropolis Test Watcher
Monitors the project for new/changed Python files and runs pytest automatically.
Skips benchmark tests (require API keys).
"""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

# ── Config ────────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parents[2]
WATCH_DIRS = [PROJECT_ROOT / "services", PROJECT_ROOT / "tests"]
IGNORE_PATHS = [
    PROJECT_ROOT / "tests" / "benchmark",
    PROJECT_ROOT / ".claude",
]
DEBOUNCE_SECONDS = 1.5

# ── Colours ───────────────────────────────────────────────────────────────────
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
DIM    = "\033[2m"
RESET  = "\033[0m"


def c(text, colour):
    return f"{colour}{text}{RESET}" if sys.stdout.isatty() else text


def banner(msg, colour=CYAN):
    print(f"\n{c('─' * 60, colour)}")
    print(f"{c(f'  {msg}', colour + BOLD)}")
    print(f"{c('─' * 60, colour)}\n")


# ── Test runner ───────────────────────────────────────────────────────────────
def run_tests(trigger_path: str = None):
    if trigger_path:
        print(c(f"  ↳ triggered by: {Path(trigger_path).relative_to(PROJECT_ROOT)}", DIM))

    result = subprocess.run(
        [sys.executable, "-m", "pytest",
         "tests/",
         "--ignore=tests/benchmark",
         "-v",
         "--tb=short",
         "--no-header"],
        cwd=PROJECT_ROOT,
        capture_output=False,
    )

    if result.returncode == 0:
        banner("ALL TESTS PASSED ✓", GREEN)
    else:
        banner("TESTS FAILED ✗", RED)

    return result.returncode


# ── Debouncer ─────────────────────────────────────────────────────────────────
class Debouncer:
    def __init__(self, func, delay):
        self._func = func
        self._delay = delay
        self._timer = None
        self._lock = threading.Lock()
        self._pending_path = None

    def trigger(self, path: str):
        with self._lock:
            self._pending_path = path
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(self._delay, self._fire)
            self._timer.start()

    def _fire(self):
        with self._lock:
            path = self._pending_path
            self._timer = None
        self._func(path)


# ── File event handler ────────────────────────────────────────────────────────
class ChangeHandler(FileSystemEventHandler):
    def __init__(self, debouncer: Debouncer):
        self._debouncer = debouncer

    def _should_ignore(self, path: str) -> bool:
        p = Path(path)
        if p.suffix != ".py":
            return True
        for ignored in IGNORE_PATHS:
            try:
                p.relative_to(ignored)
                return True
            except ValueError:
                pass
        # skip __pycache__ and pytest cache
        if any(part.startswith(("__pycache__", ".pytest_cache")) for part in p.parts):
            return True
        return False

    def on_modified(self, event):
        if not event.is_directory and not self._should_ignore(event.src_path):
            self._debouncer.trigger(event.src_path)

    def on_created(self, event):
        if not event.is_directory and not self._should_ignore(event.src_path):
            print(c(f"\n  New file detected: {event.src_path}", YELLOW))
            self._debouncer.trigger(event.src_path)


# ── Entry point ───────────────────────────────────────────────────────────────
def main():
    banner("Acropolis Test Watcher — starting", CYAN)
    print(f"  Watching: {', '.join(str(d.relative_to(PROJECT_ROOT)) for d in WATCH_DIRS if d.exists())}")
    print(f"  Ignoring: {', '.join(str(d.relative_to(PROJECT_ROOT)) for d in IGNORE_PATHS)}")
    print(f"  Debounce: {DEBOUNCE_SECONDS}s\n")

    debouncer = Debouncer(run_tests, DEBOUNCE_SECONDS)
    handler = ChangeHandler(debouncer)
    observer = Observer()

    for watch_dir in WATCH_DIRS:
        if watch_dir.exists():
            observer.schedule(handler, str(watch_dir), recursive=True)

    observer.start()

    # Run tests immediately on startup
    banner("Running initial test suite...", YELLOW)
    run_tests()

    print(c("\n  Watching for changes — Ctrl+C to stop\n", DIM))

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print(c("\n  Stopping watcher.", DIM))
        observer.stop()

    observer.join()


if __name__ == "__main__":
    main()
