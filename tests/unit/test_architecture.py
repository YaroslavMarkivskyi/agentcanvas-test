from __future__ import annotations

import ast
from pathlib import Path


def _imports_from(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            module = node.module
            imports.add(module)
    return imports


def test_domain_and_application_do_not_import_adapters() -> None:
    src_root = Path("src/greeter")
    domain_imports = set()
    application_imports = set()
    for path in (src_root / "domain").rglob("*.py"):
        domain_imports.update(_imports_from(path))
    for path in (src_root / "application").rglob("*.py"):
        application_imports.update(_imports_from(path))

    assert "greeter.application" not in domain_imports
    assert "greeter.adapters" not in domain_imports
    assert "greeter.adapters" not in application_imports
