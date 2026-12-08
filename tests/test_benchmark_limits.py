"""`scripts/benchmark.py --check` (audit 2026-12-08, A5): every measured report has its limit,
and no limit is left of a report that is no longer measured."""

import ast
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "benchmark.py"


def _dict_keys(tree: ast.Module, name: str) -> set[str]:
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)
            and isinstance(node.value, ast.Dict)
        ):
            return {str(k.value) for k in node.value.keys if isinstance(k, ast.Constant)}
    raise AssertionError(f"{name} not found in {SCRIPT.name}")


def test_every_measured_report_has_a_limit():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    assert _dict_keys(tree, "cases") == _dict_keys(tree, "LIMITS_MS")
