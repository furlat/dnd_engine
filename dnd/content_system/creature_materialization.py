"""Canonical runtime adapter for creature recipes."""

from __future__ import annotations

from dnd.types.position import WorldPosition, PlanarPosition

from typing import TypeVar, overload
from uuid import UUID

from dnd.content_system.bootstrap import bootstrap_content_system
from dnd.content_system.creature_bindings import (
    CREATURE_RUNTIME_BINDINGS,
    CreatureRuntimeBinding,
    CreatureRuntimeBindingRegistry,
)
from dnd.content_system.runtime import (
    SERVER_CONTENT_SYSTEM_RUNTIME,
    ContentSystemRuntime,
)
from dnd.core.content.identities import ContentDefinitionKind
from dnd.core.content.materialization import (
    CreatureBuildContext,
    CreatureDeploymentRole,
    CreaturePossessionMode,
)
from dnd.core.content.recipes import ContentRecipe
from dnd.core.content.registration import ContentDeclaration
from dnd.entity import Entity


_EntityT = TypeVar("_EntityT", bound=Entity)


def _ensure_content_system(runtime: ContentSystemRuntime) -> None:
    if runtime.is_installed:
        return
    runtime.install(bootstrap_content_system())


def resolve_creature_recipe(
    recipe: ContentRecipe,
    *,
    runtime: ContentSystemRuntime = SERVER_CONTENT_SYSTEM_RUNTIME,
) -> ContentDeclaration:
    """Resolve one exact creature recipe through the sole process registry."""
    _ensure_content_system(runtime)
    recipe.verify_integrity()
    if recipe.ref.definition_kind != ContentDefinitionKind.CREATURE:
        raise TypeError(
            f"Creature materialization requires a creature recipe; got "
            f"{recipe.ref.definition_kind.value}",
        )
    return runtime.require().registry.resolve_factory(recipe.ref)


@overload
def materialize_creature(
    recipe: ContentRecipe,
    *,
    runtime_entity_uuid: UUID,
    display_name: str,
    faction: str | None,
    position: WorldPosition,
    deployment_role: CreatureDeploymentRole,
    possession_mode: CreaturePossessionMode,
    expected_type: type[_EntityT],
    binding_registry: CreatureRuntimeBindingRegistry = CREATURE_RUNTIME_BINDINGS,
    runtime: ContentSystemRuntime = SERVER_CONTENT_SYSTEM_RUNTIME,
) -> _EntityT: ...


@overload
def materialize_creature(
    recipe: ContentRecipe,
    *,
    runtime_entity_uuid: UUID,
    display_name: str,
    faction: str | None,
    position: WorldPosition,
    deployment_role: CreatureDeploymentRole,
    possession_mode: CreaturePossessionMode,
    expected_type: None = None,
    binding_registry: CreatureRuntimeBindingRegistry = CREATURE_RUNTIME_BINDINGS,
    runtime: ContentSystemRuntime = SERVER_CONTENT_SYSTEM_RUNTIME,
) -> Entity: ...


def materialize_creature(
    recipe: ContentRecipe,
    *,
    runtime_entity_uuid: UUID,
    display_name: str,
    faction: str | None,
    position: WorldPosition,
    deployment_role: CreatureDeploymentRole,
    possession_mode: CreaturePossessionMode,
    expected_type: type[_EntityT] | None = None,
    binding_registry: CreatureRuntimeBindingRegistry = CREATURE_RUNTIME_BINDINGS,
    runtime: ContentSystemRuntime = SERVER_CONTENT_SYSTEM_RUNTIME,
) -> Entity | _EntityT:
    """Construct and identity-check one creature through the frozen registry."""
    resolve_creature_recipe(recipe, runtime=runtime)
    context = CreatureBuildContext(
        runtime_entity_uuid=runtime_entity_uuid,
        requested_ref=recipe.ref,
        display_name=display_name,
        faction=faction,
        position=position,
        deployment_role=deployment_role,
        possession_mode=possession_mode,
    )
    result = runtime.materialize(recipe, context)
    try:
        if not isinstance(result, Entity):
            raise TypeError(
                f"Creature factory {recipe.ref.identity_key} returned "
                f"{type(result).__module__}.{type(result).__name__}",
            )
        if (
            result.uuid != context.runtime_entity_uuid
            or result.source_entity_uuid != context.runtime_entity_uuid
        ):
            raise ValueError(
                f"Creature factory {recipe.ref.identity_key} did not preserve its "
                "exact runtime entity/source UUID",
            )
        if result.content_ref != recipe.ref:
            raise ValueError(
                f"Creature factory {recipe.ref.identity_key} did not bind its exact "
                "content reference",
            )
        if expected_type is not None and not isinstance(result, expected_type):
            raise TypeError(
                f"Creature factory {recipe.ref.identity_key} returned "
                f"{type(result).__module__}.{type(result).__name__}; expected "
                f"{expected_type.__module__}.{expected_type.__name__}",
            )
        if result.creation_committed:
            raise RuntimeError(
                "creature factory committed creation before its owning root",
            )
        binding_registry.bind(
            CreatureRuntimeBinding(
                runtime_entity_uuid=result.uuid,
                recipe=recipe,
                content_set_digest=runtime.require().content_set_digest,
                deployment_role=deployment_role,
                possession_mode=possession_mode,
            ),
        )
        return result
    except BaseException:
        if isinstance(result, Entity):
            binding_registry.discard(result.uuid)
            if Entity.get(result.uuid) is result and not result.creation_committed:
                result.discard_uncommitted()
        raise
