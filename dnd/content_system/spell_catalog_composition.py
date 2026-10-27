"""Deployment-safe composition of built-in spell-catalog rows.

The core ``dnd.spells`` package owns its native public spell inventory and
must remain importable while ``dnd.actions_functional`` is still initializing.
Extension spells are joined here, above both the spell and extension packages,
so a native spell module never imports an extension package.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import cast

from dnd.actions import SpellAction
from dnd.core.content.registration import ContentDeclaration
from dnd.spells.catalog_content import (
    SPELL_CATALOG_METADATA_BY_CLASS,
    SPELL_CONTENT_DECLARATIONS_BY_CLASS,
    SPELL_CONTENT_IDENTITY_SPECS,
)
from dnd.spells.content_metadata import (
    SpellCatalogMetadata,
)
from dnd.spells.reaction_spell_content import (
    LEARNED_REACTION_SPELL_SPECS,
    LearnedReactionHandlerFactory,
)
from dnd.spells.infernal import (
    HELLISH_REBUKE_METADATA,
    HELLISH_REBUKE_SPELL_DECLARATION,
    THAUMATURGY_METADATA,
    THAUMATURGY_SPELL_DECLARATION,
    Thaumaturgy,
    create_hellish_rebuke_reaction_handler,
)


@dataclass(frozen=True, slots=True)
class SpellCatalogCompositionRow:
    """One exact runtime class, declaration, and authored catalog record."""

    display_name: str
    spell_type: type[SpellAction] | None
    declaration: ContentDeclaration
    metadata: SpellCatalogMetadata
    school: str
    level: int
    catalog_order: int
    reaction_handler_factory: LearnedReactionHandlerFactory | None = None

    def __post_init__(self) -> None:
        if (self.spell_type is None) == (
            self.reaction_handler_factory is None
        ):
            raise ValueError(
                "Spell composition must own exactly one playable runtime "
                "surface",
            )


_NATIVE_ROWS: tuple[SpellCatalogCompositionRow, ...] = tuple(
    SpellCatalogCompositionRow(
        display_name=spec.display_name,
        spell_type=spec.spell_type,
        declaration=SPELL_CONTENT_DECLARATIONS_BY_CLASS[spec.spell_type],
        metadata=SPELL_CATALOG_METADATA_BY_CLASS[spec.spell_type],
        school=spec.school,
        level=spec.level,
        catalog_order=spec.sort_order,
    )
    for spec in SPELL_CONTENT_IDENTITY_SPECS
)

_INFERNAL_ROWS: tuple[SpellCatalogCompositionRow, ...] = (
    SpellCatalogCompositionRow(
        display_name="Thaumaturgy",
        spell_type=Thaumaturgy,
        declaration=THAUMATURGY_SPELL_DECLARATION,
        metadata=THAUMATURGY_METADATA,
        school="transmutation",
        level=0,
        catalog_order=25,
    ),
    SpellCatalogCompositionRow(
        display_name="Hellish Rebuke",
        spell_type=None,
        declaration=HELLISH_REBUKE_SPELL_DECLARATION,
        metadata=HELLISH_REBUKE_METADATA,
        school="evocation",
        level=1,
        catalog_order=185,
        reaction_handler_factory=create_hellish_rebuke_reaction_handler,
    ),
)

_LEARNED_REACTION_ROWS: tuple[SpellCatalogCompositionRow, ...] = tuple(
    SpellCatalogCompositionRow(
        display_name=spec.display_name,
        spell_type=None,
        declaration=spec.declaration,
        metadata=spec.metadata,
        school=spec.school,
        level=spec.level,
        catalog_order=spec.catalog_order,
        reaction_handler_factory=spec.handler_factory,
    )
    for spec in LEARNED_REACTION_SPELL_SPECS
)

# Keep the explicit authored public order without making an extension a
# dependency of the native spell package.
SPELL_CATALOG_COMPOSITION_ROWS: tuple[
    SpellCatalogCompositionRow,
    ...,
] = tuple(sorted(
    (
        *_NATIVE_ROWS,
        *_INFERNAL_ROWS,
        *_LEARNED_REACTION_ROWS,
    ),
    key=lambda row: row.catalog_order,
))
SPELL_CATALOG_COMPOSITION_BY_CLASS = MappingProxyType({
    cast(type[SpellAction], row.spell_type): row
    for row in SPELL_CATALOG_COMPOSITION_ROWS
    if row.spell_type is not None
})
SPELL_CATALOG_COMPOSITION_BY_NAME = MappingProxyType({
    row.display_name: row
    for row in SPELL_CATALOG_COMPOSITION_ROWS
})
SPELL_CATALOG_COMPOSITION_BY_ID = MappingProxyType({
    row.metadata.catalog_id: row
    for row in SPELL_CATALOG_COMPOSITION_ROWS
})

if not (
    len(SPELL_CATALOG_COMPOSITION_ROWS)
    == len(SPELL_CATALOG_COMPOSITION_BY_NAME)
    == len(SPELL_CATALOG_COMPOSITION_BY_ID)
):
    raise ValueError("Spell catalog composition contains duplicate identities")
if len(SPELL_CATALOG_COMPOSITION_BY_CLASS) != sum(
    row.spell_type is not None
    for row in SPELL_CATALOG_COMPOSITION_ROWS
):
    raise ValueError("Spell catalog composition contains duplicate classes")


__all__ = [
    "SPELL_CATALOG_COMPOSITION_BY_CLASS",
    "SPELL_CATALOG_COMPOSITION_BY_ID",
    "SPELL_CATALOG_COMPOSITION_BY_NAME",
    "SPELL_CATALOG_COMPOSITION_ROWS",
    "SpellCatalogCompositionRow",
]
