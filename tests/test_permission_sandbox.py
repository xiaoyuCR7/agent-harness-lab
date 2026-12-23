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
