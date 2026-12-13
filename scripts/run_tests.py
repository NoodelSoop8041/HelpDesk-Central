import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "docker-compose.test.yml"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run HelpDesk Central tests in isolated Docker services."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--backend-only",
        action="store_true",
        help="Run backend tests, including PostgreSQL integration tests.",
    )
    group.add_argument(
        "--frontend-only",
        action="store_true",
        help="Run the frontend Vitest suite.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if shutil.which("docker") is None:
        print(
            "Docker was not found. Install Docker with the Compose v2 plugin.",
            file=sys.stderr,
        )
        return 2

    project_name = f"helpdesk-tests-{os.getpid()}"
    compose = [
        "docker",
        "compose",
        "--project-directory",
        str(ROOT),
        "--file",
        str(COMPOSE_FILE),
        "--project-name",
        project_name,
    ]

    suites = []
    if not args.frontend_only:
        suites.append(
            (
                "Backend (Pytest and PostgreSQL integration)",
                "test-backend",
                ["pytest", "-q", "-rs"],
            )
        )
    if not args.backend_only:
        suites.append(("Frontend (Vitest)", "test-frontend", ["npm", "test"]))

    results: dict[str, int] = {}
    cleanup_status = 0

    try:
        for label, service, test_command in suites:
            print(f"\n== {label} ==", flush=True)
            command = [
                *compose,
                "run",
                "--build",
                "--rm",
                service,
                *test_command,
            ]
            try:
                completed = subprocess.run(command, cwd=ROOT, check=False)
            except OSError as error:
                print(f"Could not start {label}: {error}", file=sys.stderr)
                results[label] = 127
                break
            results[label] = completed.returncode
    finally:
        print("\n== Cleaning isolated test project ==", flush=True)
        try:
            cleanup = subprocess.run(
                [*compose, "down", "--remove-orphans"],
                cwd=ROOT,
                check=False,
            )
            cleanup_status = cleanup.returncode
        except OSError as error:
            print(f"Could not clean up the test project: {error}", file=sys.stderr)
            cleanup_status = 1

    print("\n== Test summary ==", flush=True)
    for label, _, _ in suites:
        if label not in results:
            print(f"{label}: NOT RUN")
        elif results[label] == 0:
            print(f"{label}: PASSED")
        else:
            print(f"{label}: FAILED (exit {results[label]})")

    if cleanup_status:
        print(f"Test-project cleanup: FAILED (exit {cleanup_status})")
    else:
        print("Test-project cleanup: PASSED")

    return int(any(results.values()) or cleanup_status != 0)


if __name__ == "__main__":
    raise SystemExit(main())
