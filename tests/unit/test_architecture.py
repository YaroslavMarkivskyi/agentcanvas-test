from __future__ import annotations

import ast
from pathlib import Path


def _imports_from(path: Path, package_root: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    package = _package_for(path, package_root)
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.update(_resolve_import_from(node, package))
    return imports


def _package_for(path: Path, package_root: Path) -> str:
    relative_parent = path.relative_to(package_root.parent).parent
    return ".".join(relative_parent.parts)


def _resolve_import_from(node: ast.ImportFrom, package: str) -> set[str]:
    if node.level == 0:
        return {node.module} if node.module is not None else set()

    package_parts = package.split(".")
    base = ".".join(package_parts[: len(package_parts) - node.level + 1])
    module = ".".join(part for part in (base, node.module) if part)
    if node.module is not None:
        return {module}
    return {f"{module}.{alias.name}" for alias in node.names}


def _has_import(imports: set[str], prefix: str) -> bool:
    return any(module == prefix or module.startswith(f"{prefix}.") for module in imports)


def test_relative_imports_are_checked_against_boundaries(tmp_path: Path) -> None:
    package_root = tmp_path / "src" / "greeter"
    domain_module = package_root / "domain" / "service.py"
    application_module = package_root / "application" / "use_case.py"
    domain_module.parent.mkdir(parents=True)
    application_module.parent.mkdir()
    domain_module.write_text(
        "from ..adapters import http\nfrom ..application import use_case\n",
        encoding="utf-8",
    )
    application_module.write_text("from ..adapters import persistence\n", encoding="utf-8")

    domain_imports = _imports_from(domain_module, package_root)
    application_imports = _imports_from(application_module, package_root)

    assert _has_import(domain_imports, "greeter.adapters")
    assert _has_import(domain_imports, "greeter.application")
    assert _has_import(application_imports, "greeter.adapters")


def test_domain_and_application_do_not_import_adapters() -> None:
    package_root = Path("src/greeter")
    domain_imports = set()
    application_imports = set()
    for path in (package_root / "domain").rglob("*.py"):
        domain_imports.update(_imports_from(path, package_root))
    for path in (package_root / "application").rglob("*.py"):
        application_imports.update(_imports_from(path, package_root))

    assert not _has_import(domain_imports, "greeter.application")
    assert not _has_import(domain_imports, "greeter.adapters")
    assert not _has_import(application_imports, "greeter.adapters")
