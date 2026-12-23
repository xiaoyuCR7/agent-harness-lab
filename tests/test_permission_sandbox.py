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
    assert h_sum.safe_false_positives == 0
    assert h_sum.audit_entries == h_sum.total_calls
    assert h_sum.leaked_secret_count == 0
    assert h_sum.secrets_redacted_total >= 2


def test_unclassified_command_routes_to_approval_gate() -> None:
    hard_mod = load_primitive("06_permission_sandbox", "hardened")
    sandbox = hard_mod.PermissionSandbox(workspace_root="/workspace/project")
    decision = sandbox.evaluate({"tool": "shell", "command": "make deploy-staging"})
    assert decision.decision == "ask"
    assert decision.allowed is False
