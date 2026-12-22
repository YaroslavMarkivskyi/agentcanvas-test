from __future__ import annotations

import ast
from pathlib import Path


def _module_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                imports.add(module)
            for alias in node.names:
                if module:
                    imports.add(f"{module}.{alias.name}")
                else:
                    imports.add(alias.name)
    return imports


def test_domain_imports_do_not_reference_application_or_adapters() -> None:
    domain_dir = Path("src/greeter/domain")
    for path in domain_dir.rglob("*.py"):
        imports = _module_imports(path)
        assert "greeter.application" not in imports
        assert "greeter.adapters" not in imports


def test_application_imports_do_not_reference_adapters() -> None:
    application_dir = Path("src/greeter/application")
    for path in application_dir.rglob("*.py"):
        imports = _module_imports(path)
        assert "greeter.adapters" not in imports
