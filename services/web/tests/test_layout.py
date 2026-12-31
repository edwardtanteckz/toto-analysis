"""The rules between the services: web reaches core only through toto_core.interface, and core never imports web."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from toto_core import interface

SERVICES = Path(__file__).resolve().parents[2]
CORE, WEB = SERVICES / "core", SERVICES / "web"
CORE_PACKAGES = {p.name for p in CORE.iterdir() if (p / "__init__.py").exists()}


def files(folder):
    return [p for p in folder.rglob("*.py") if "tests" not in p.parts]


def imports(path):
    """(module, imported name or None) for every import in a file, including the ones inside functions."""
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from ((a.name, None) for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield from ((node.module or "", a.name) for a in node.names)


def test_the_core_packages_are_found():
    assert {"analysis", "jobs", "rl", "sgpools", "toto_core"} <= CORE_PACKAGES


@pytest.mark.parametrize("path", files(WEB), ids=lambda p: p.name)
def test_web_uses_only_the_interface(path):
    for module, name in imports(path):
        if module.split(".")[0] in CORE_PACKAGES:
            assert (module, name) == ("toto_core", "interface") or module == "toto_core.interface", f"{path.name}: {module} {name}"


@pytest.mark.parametrize("path", files(CORE), ids=lambda p: str(p.relative_to(CORE)))
def test_core_never_imports_web(path):
    assert not [m for m, _ in imports(path) if m.split(".")[0] == "website"]


def test_every_name_web_uses_is_in_the_interface():
    used = set()
    for path in files(WEB):
        used |= {n for m, n in imports(path) if m == "toto_core.interface"}
        used |= {n.attr for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                 if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "core"}
    assert used and used <= set(interface.__all__)
    assert all(hasattr(interface, n) for n in interface.__all__)
