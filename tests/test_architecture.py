"""Kiểm tra quy tắc phụ thuộc giữa các lớp (docs/architecture.md) để code không rối dần."""

import ast
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).parent.parent / "src" / "stoa_keep"

# lớp -> các lớp KHÔNG được import
FORBIDDEN_IMPORTS = {
    "core": {"web", "modules", "ai"},
    "ai": {"web", "modules"},
    "web": {"modules", "ai"},
}


def imported_stoa_layers(path: Path) -> set[str]:
    """Trả về các lớp (core, web, modules, ai) mà file import."""
    layers = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        for name in names:
            parts = name.split(".")
            if parts[0] == "stoa_keep" and len(parts) > 1:
                layers.add(parts[1])
    return layers


@pytest.mark.parametrize("layer", sorted(FORBIDDEN_IMPORTS))
def test_layer_does_not_import_forbidden_layers(layer):
    for path in (PACKAGE_DIR / layer).rglob("*.py"):
        violations = imported_stoa_layers(path) & FORBIDDEN_IMPORTS[layer]
        assert not violations, f"{path.relative_to(PACKAGE_DIR)} import {violations}"


def test_modules_do_not_import_each_other():
    modules_dir = PACKAGE_DIR / "modules"
    for module_dir in (p for p in modules_dir.iterdir() if p.is_dir() and p.name != "__pycache__"):
        for path in module_dir.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    parts = node.module.split(".")
                    if parts[:2] == ["stoa_keep", "modules"] and len(parts) > 2:
                        assert parts[2] == module_dir.name, (
                            f"{path.relative_to(PACKAGE_DIR)} import module khác: {node.module}"
                        )
