"""Import-direction gates for native and extension spell catalog composition."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path


_ROOT = Path(__file__).resolve().parents[2]


def test_content_bootstrap_and_composed_spell_catalog_cold_start() -> None:
    """A fresh process must not cycle through extensions while dnd.spells loads."""
    script = """
from dnd.content_system.bootstrap import bootstrap_content_system
from dnd.spells.catalog_content import SPELL_CONTENT_IDENTITY_BY_NAME
loaded = bootstrap_content_system(pack_roots=())
assert len(loaded.registry.declarations) > 0
assert "Fire Bolt" in SPELL_CONTENT_IDENTITY_BY_NAME
retired = {"spell.aegis_spark", "condition.aegis_spark", "class_feature.aegis_training", "spell.necrotic_bless"}
assert not retired.intersection(row.ref.content_id for row in loaded.registry.declarations.values())
from dnd.content_system.spell_catalog_composition import SPELL_CATALOG_COMPOSITION_BY_NAME
assert "Aegis Spark" not in SPELL_CATALOG_COMPOSITION_BY_NAME
assert "Necrotic Bless" not in SPELL_CATALOG_COMPOSITION_BY_NAME
assert {"Bless", "Bane"} <= SPELL_CATALOG_COMPOSITION_BY_NAME.keys()
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr


def test_native_spell_catalog_has_no_extension_dependency() -> None:
    """The native spell package cannot reach upward into extension content."""
    source_path = _ROOT / "dnd" / "spells" / "catalog_content.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    imported_modules = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module or ""
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }

    assert not any(
        module == "dnd.extensions"
        or module.startswith("dnd.extensions.")
        for module in imported_modules
    )


def test_high_level_summon_recipes_can_load_before_content_installation() -> None:
    """Concrete recipe dependencies cannot require an earlier installer import."""
    script = """
from dnd.monsters.high_level_spell_summons import HIGH_LEVEL_SPELL_SUMMON_DECLARATIONS
from dnd.content_system.bootstrap import bootstrap_content_system
recipes = HIGH_LEVEL_SPELL_SUMMON_DECLARATIONS
assert len(recipes) == 12
loaded = bootstrap_content_system(pack_roots=())
for recipe in recipes:
    assert loaded.registry.resolve_factory(recipe.ref).ref == recipe.ref
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
