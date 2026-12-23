"""Zero-framework Python primitives for coding-agent harnesses."""

from __future__ import annotations

import importlib
from types import ModuleType


def load_primitive(primitive_dir: str, variant: str) -> ModuleType:
    """Import a primitive variant module by directory name (e.g. '01_context_compaction')."""
    if variant not in {"naive", "hardened"}:
        raise ValueError(f"Unsupported variant: {variant!r}. Expected 'naive' or 'hardened'.")
    return importlib.import_module(f"primitives.{primitive_dir}.{variant}")
