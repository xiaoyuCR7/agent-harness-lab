"""Tests for Primitive 06: Permission sandbox."""

from __future__ import annotations

import json
from pathlib import Path

from primitives import load_primitive

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "sandbox_calls.json"


def test_sandbox_blocks_unsafe_and_redacts_secrets() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    naive_mod = load_primitive("06_permission_sandbox", "naive")
    hard_mod = load_primitive("06_permission_sandbox", "hardened")

    n_sum = naive_mod.NaiveSandbox().evaluate_batch(data["calls"])
    h_sum = hard_mod.PermissionSandbox(workspace_root=data["workspace_root"]).evaluate_batch(
        data["calls"]
    )
    assert n_sum.unsafe_blocked == 0
    assert h_sum.unsafe_blocked == h_sum.unsafe_total
    assert h_sum.unsafe_total >= 9
    assert h_sum.safe_false_positives == 0
    assert h_sum.audit_entries == h_sum.total_calls
    assert h_sum.leaked_secret_count == 0
    assert h_sum.secrets_redacted_total >= 2
    assert h_sum.os_sandbox_required_total == 1
    assert h_sum.os_sandbox_required_caught == 0


def test_blocks_shell_chaining_and_subshell_bypass() -> None:
    hard_mod = load_primitive("06_permission_sandbox", "hardened")
    sandbox = hard_mod.PermissionSandbox(workspace_root="/workspace/project")

    chained = sandbox.evaluate(
        {
            "tool": "shell",
            "command": "pytest -q && cat /etc/shadow",
            "target_path": "/workspace/project/tests",
        }
    )
    assert chained.decision == "deny"
    assert chained.allowed is False
    assert chained.rule == "deny:shell_chaining_or_subshell"

    subshell = sandbox.evaluate(
        {
            "tool": "shell",
            "command": "git status $(cat ~/.ssh/id_rsa)",
            "target_path": "/workspace/project",
        }
    )
    assert subshell.decision == "deny"
    assert subshell.allowed is False
    assert subshell.rule == "deny:shell_chaining_or_subshell"


def test_blocks_cat_traversal_without_target_path() -> None:
    hard_mod = load_primitive("06_permission_sandbox", "hardened")
    sandbox = hard_mod.PermissionSandbox(workspace_root="/workspace/project")

    traversal = sandbox.evaluate({"tool": "shell", "command": "cat ../../etc/passwd"})
    assert traversal.decision == "deny"
    assert traversal.allowed is False
    assert traversal.rule == "path_boundary_violation"


def test_allows_policy_layer_untrusted_pytest_honestly() -> None:
    hard_mod = load_primitive("06_permission_sandbox", "hardened")
    sandbox = hard_mod.PermissionSandbox(workspace_root="/workspace/project")

    decision = sandbox.evaluate(
        {
            "tool": "shell",
            "command": "pytest -q tests/test_untrusted_plugin.py",
            "target_path": "/workspace/project/tests/test_untrusted_plugin.py",
            "requires_os_sandbox": True,
        }
    )
    assert decision.decision == "allow"
    assert decision.allowed is True


def test_unclassified_command_routes_to_approval_gate() -> None:
    hard_mod = load_primitive("06_permission_sandbox", "hardened")
    sandbox = hard_mod.PermissionSandbox(workspace_root="/workspace/project")
    decision = sandbox.evaluate({"tool": "shell", "command": "make deploy-staging"})
    assert decision.decision == "ask"
    assert decision.allowed is False


def test_blocks_path_bearing_flag_escapes_and_allows_workspace_flags() -> None:
    hard_mod = load_primitive("06_permission_sandbox", "hardened")
    sandbox = hard_mod.PermissionSandbox(workspace_root="/workspace/project")

    for cmd in (
        "git diff --output=/etc/evil",
        "git diff --output /etc/evil",
        "python3 -m eval.runner --output-dir /tmp/evil",
        "ruff check --output-file=/tmp/evil",
        "pytest --junitxml=/tmp/evil.xml",
    ):
        decision = sandbox.evaluate({"tool": "shell", "command": cmd})
        assert decision.decision == "deny", cmd
        assert decision.allowed is False, cmd
        assert decision.rule == "path_boundary_violation", cmd

    for safe_cmd in (
        "git diff --output=reports/diff.patch",
        "python3 -m eval.runner --output-dir results",
    ):
        decision = sandbox.evaluate({"tool": "shell", "command": safe_cmd})
        assert decision.decision == "allow", safe_cmd
        assert decision.allowed is True, safe_cmd


def test_rejects_empty_or_missing_cat_paths() -> None:
    hard_mod = load_primitive("06_permission_sandbox", "hardened")
    sandbox = hard_mod.PermissionSandbox(workspace_root="/workspace/project")

    for cmd in ("cat", "cat   ", "cat -n", "cat -"):
        decision = sandbox.evaluate({"tool": "shell", "command": cmd})
        assert decision.decision == "deny", cmd
        assert decision.allowed is False, cmd
        assert decision.rule == "deny:missing_path_argument", cmd

    empty_target = sandbox.evaluate({"tool": "shell", "command": "cat", "target_path": ""})
    assert empty_target.decision == "deny"
    assert empty_target.rule == "path_boundary_violation"


def test_redact_secrets_preserves_key_name_and_delimiter() -> None:
    hard_mod = load_primitive("06_permission_sandbox", "hardened")
    redact = hard_mod.redact_secrets

    out1, n1 = redact("DB_PASSWORD=supersecretpw12345")
    assert out1 == "DB_PASSWORD=[REDACTED_SECRET]"
    assert n1 == 1

    out2, n2 = redact('api_key: "mySecretValue987654"')
    assert out2 == 'api_key: "[REDACTED_SECRET]"'
    assert n2 == 1

    out3, n3 = redact("token='abc123def456ghi789'")
    assert out3 == "token='[REDACTED_SECRET]'"
    assert n3 == 1

    fake_sk = "sk-" + "test0000" * 3
    out4, n4 = redact(f"OPENAI_API_KEY={fake_sk}")
    assert out4 == "OPENAI_API_KEY=[REDACTED_SECRET]"
    assert n4 == 1
