"""Deterministic generator for the offline replay fixtures.

Generates `tool_catalog_40.json` and `build_test_logs.json` in `fixtures/` so
`make bench` reproduces identical byte-level inputs with zero external network
access or oversized repetitive JSON blobs committed to git.
"""

from __future__ import annotations

import json
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent


def build_tool_catalog() -> dict[str, object]:
    domains = [
        ("git", ["status", "diff", "log", "blame", "show_commit", "branch_list"]),
        ("fs", ["read_file", "write_file", "search_glob", "grep_text", "stat_path", "list_dir"]),
        ("test", ["run_pytest", "run_coverage", "list_failed_tests", "rerun_flaky"]),
        ("lint", ["run_ruff", "run_mypy", "format_check", "check_imports"]),
        ("db", ["explain_query", "inspect_schema", "list_tables", "sample_rows"]),
        ("docker", ["ps", "logs", "inspect_image", "exec_cmd"]),
        ("http", ["get_endpoint", "post_webhook", "check_health", "trace_headers"]),
        ("obs", ["query_metrics", "fetch_traces", "search_logs", "list_alerts"]),
        ("docs", ["lookup_symbol", "render_markdown", "validate_links", "extract_toc"]),
    ]
    tools = []
    for domain, actions in domains:
        for action in actions:
            name = f"{domain}_{action}"
            tools.append(
                {
                    "name": name,
                    "description": (
                        f"Execute {domain} operation '{action}' against the local workspace "
                        "or configured service with structured JSON output."
                    ),
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "target": {
                                "type": "string",
                                "description": f"Target resource, path, or identifier for {name}.",
                            },
                            "options": {
                                "type": "object",
                                "description": (
                                    f"Optional flags controlling {action} execution behavior."
                                ),
                            },
                            "timeout_sec": {
                                "type": "integer",
                                "description": "Maximum execution time in seconds.",
                                "default": 30,
                            },
                            "format": {
                                "type": "string",
                                "enum": ["json", "text"],
                                "description": "Output serialization format.",
                            },
                        },
                        "required": ["target"],
                    },
                }
            )
    dynamic_tool = {
        "name": "sec_scan_secrets",
        "description": (
            "Scan workspace diffs and staged files for leaked API keys, tokens, or credentials."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Directory or git ref to scan."},
                "strict": {
                    "type": "boolean",
                    "description": "Fail on low-confidence matches.",
                    "default": True,
                },
            },
            "required": ["target"],
        },
    }
    return {
        "tools": tools,
        "pinned_names": ["fs_read_file"],
        "dynamic_tool": dynamic_tool,
        "dynamic_register_turn": 4,
        "turns": [
            {
                "user_query": "Inspect recent git diff for the billing refactor.",
                "search_query": "git diff status",
            },
            {
                "user_query": "Run pytest on the failing idempotency tests.",
                "search_query": "run pytest failed tests",
            },
            {
                "user_query": "Check type errors with mypy and ruff.",
                "search_query": "lint ruff mypy",
            },
            {
                "user_query": "Inspect database schema for the ledger table.",
                "search_query": "db inspect schema tables",
            },
            {
                "user_query": "Scan staged changes for accidental secrets.",
                "search_query": "scan secrets tokens",
            },
            {
                "user_query": "Verify service health endpoint after patch.",
                "search_query": "http check health",
            },
        ],
    }


def build_test_logs() -> dict[str, object]:
    pytest_lines = [
        "$ pytest -vv tests/",
        "platform linux -- Python 3.11.2, pytest-8.3.0",
        "rootdir: /workspace/billing-service",
        "collected 420 items",
        "",
    ]
    for i in range(1, 419):
        if i == 210:
            pytest_lines.append(
                "tests/test_idempotency.py::test_concurrent_post_entry FAILED [ 50%]"
            )
            pytest_lines.append(
                "  ROOT_CAUSE_NEEDLE: Race window between lookup and insert when lock_timeout=0"
            )
        else:
            pytest_lines.append(
                f"tests/suite_{i % 12:02d}/test_case_{i:03d}.py::test_behavior_{i:03d} "
                f"PASSED [{i * 100 // 420:3d}%]"
            )
    pytest_lines.extend(
        [
            "",
            "=================================== FAILURES ===================================",
            "_________________________ test_concurrent_post_entry ___________________________",
            "tests/test_idempotency.py:88: in test_concurrent_post_entry",
            "    assert len(rows) == 1",
            "E   AssertionError: assert 2 == 1",
            "=========================== short test summary info ============================",
            "FAILED tests/test_idempotency.py::test_concurrent_post_entry - AssertionError",
            "========================= 1 failed, 419 passed in 14.22s =======================",
        ]
    )

    build_lines = [
        "$ python3 -m build && mypy src/",
        "Checking module graph for billing-service v2.4.0...",
    ]
    for i in range(1, 320):
        build_lines.append(
            f"INFO [build] compiled src/billing/module_{i:03d}.py -> "
            f"build/lib/billing/module_{i:03d}.pyc (ok, {12 + (i % 9)}ms)"
        )
    build_lines.extend(
        [
            "src/billing/store.py:74: error: Incompatible types in assignment "
            "(expression has type 'str | None', variable has type 'str')  [assignment]",
            "Found 1 error in 1 file (checked 320 source files)",
            "BUILD_EXIT_CODE=1",
        ]
    )

    return {
        "cases": [
            {
                "name": "pytest_420_run",
                "output": "\n".join(pytest_lines),
                "tail_must_contain": "FAILED tests/test_idempotency.py::test_concurrent_post_entry",
                "middle_needle": "ROOT_CAUSE_NEEDLE",
            },
            {
                "name": "build_and_mypy",
                "output": "\n".join(build_lines),
                "tail_must_contain": "Found 1 error in 1 file",
                "middle_needle": "module_150.py",
            },
        ]
    }


def main() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    (FIXTURES_DIR / "tool_catalog_40.json").write_text(
        json.dumps(build_tool_catalog(), indent=2) + "\n", encoding="utf-8"
    )
    (FIXTURES_DIR / "build_test_logs.json").write_text(
        json.dumps(build_test_logs(), indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
