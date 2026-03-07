from typing import TYPE_CHECKING, Any

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.npcs.dto import (
    DialogueChoiceCreateDTO,
    DialogueChoiceReadDTO,
    DialogueChoiceResponseDTO,
    DialogueNodeCreateDTO,
    DialogueNodeReadDTO,
    DialogueNodeResponseDTO,
    DialogueTreeCreateDTO,
    DialogueTreeReadDTO,
    NPCCreateDTO,
    NPCReadDTO,
    NPCUpdateDTO,
)
from src.modules.npcs.repositories import DialogueChoiceRepository, DialogueNodeRepository, NPCRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.types.repositories import PaginatedResult
    from src.modules.npcs.constants import TimePeriod
    from src.modules.npcs.models import DialogueNode


# ── NPC CRUD ─────────────────────────────────────────────


async def create_npc(session: "AsyncSession", data: NPCCreateDTO) -> NPCReadDTO:
    repo = NPCRepository(session)
    existing = await repo.get_by_slug(data.slug)
    if existing is not None:
        msg = f"NPC with slug '{data.slug}' already exists"
        raise ConflictError(msg)
    return await repo.save(data)


async def get_npc_by_id(session: "AsyncSession", npc_id: "uuid.UUID") -> NPCReadDTO:
    repo = NPCRepository(session)
    instance = await repo.get_by_id_or_raise(npc_id, "NPC not found")
    return NPCReadDTO.model_validate(instance)


async def get_npc_by_slug(session: "AsyncSession", slug: str) -> NPCReadDTO:
    repo = NPCRepository(session)
    instance = await repo.get_by_slug(slug)
    if instance is None:
        msg = f"NPC with slug '{slug}' not found"
        raise NotFoundError(msg)
    return NPCReadDTO.model_validate(instance)


async def get_active_npcs_for_map(
    session: "AsyncSession",
    map_id: "uuid.UUID",
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[NPCReadDTO]:
    repo = NPCRepository(session)
    return await repo.get_active_npcs_for_map(map_id, limit=limit, offset=offset)


async def get_all_npcs_for_map(
    session: "AsyncSession",
    map_id: "uuid.UUID",
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[NPCReadDTO]:
    repo = NPCRepository(session)
    return await repo.get_all_npcs_for_map(map_id, limit=limit, offset=offset)


async def update_npc(session: "AsyncSession", npc_id: "uuid.UUID", data: NPCUpdateDTO) -> NPCReadDTO:
    repo = NPCRepository(session)
    instance = await repo.get_by_id_or_raise(npc_id, "NPC not found")

    if data.slug != instance.slug:
        existing = await repo.get_by_slug(data.slug)
        if existing is not None:
            msg = f"NPC with slug '{data.slug}' already exists"
            raise ConflictError(msg)

    for field, value in data.model_dump().items():
        setattr(instance, field, value)

    return await repo.save(instance)


async def delete_npc(session: "AsyncSession", npc_id: "uuid.UUID") -> None:
    repo = NPCRepository(session)
    instance = await repo.get_by_id_or_raise(npc_id, "NPC not found")
    await repo.delete(instance)


# ── Dialogue ─────────────────────────────────────────────


async def upsert_dialogue_tree(
    session: "AsyncSession",
    npc_id: "uuid.UUID",
    data: DialogueTreeCreateDTO,
) -> DialogueTreeReadDTO:
    npc_repo = NPCRepository(session)
    await npc_repo.get_by_id_or_raise(npc_id, "NPC not found")

    node_repo = DialogueNodeRepository(session)
    choice_repo = DialogueChoiceRepository(session)

    # Validate choice references
    node_keys = {n.node_key for n in data.nodes}
    for node_input in data.nodes:
        for choice in node_input.choices:
            if choice.to_node_key is not None and choice.to_node_key not in node_keys:
                msg = f"Choice references unknown node_key '{choice.to_node_key}'"
                raise ValidationError(msg)

    # Check at least one root node
    has_root = any(n.is_root for n in data.nodes)
    if not has_root:
        msg = "Dialogue tree must have at least one root node (is_root=True)"
        raise ValidationError(msg)

    # Delete old tree
    await node_repo.delete_all_for_npc(npc_id)

    # Create nodes
    key_to_id: dict[str, object] = {}
    for node_input in data.nodes:
        node_dto = DialogueNodeCreateDTO(
            npc_id=npc_id,
            node_key=node_input.node_key,
            text=node_input.text,
            is_root=node_input.is_root,
            condition=node_input.condition,
            sort_order=node_input.sort_order,
        )
        saved_node = await node_repo.save(node_dto)
        key_to_id[node_input.node_key] = saved_node.id

    # Create choices
    for node_input in data.nodes:
        from_node_id = key_to_id[node_input.node_key]
        for choice in node_input.choices:
            to_node_id = key_to_id[choice.to_node_key] if choice.to_node_key else None
            choice_dto = DialogueChoiceCreateDTO(
                from_node_id=from_node_id,  # type: ignore[arg-type]
                to_node_id=to_node_id,  # type: ignore[arg-type]
                label=choice.label,
                sort_order=choice.sort_order,
                action=choice.action,
            )
            await choice_repo.save(choice_dto)

    return await get_dialogue_tree(session, npc_id)


async def get_dialogue_tree(session: "AsyncSession", npc_id: "uuid.UUID") -> DialogueTreeReadDTO:
    npc_repo = NPCRepository(session)
    await npc_repo.get_by_id_or_raise(npc_id, "NPC not found")

    node_repo = DialogueNodeRepository(session)
    nodes = await node_repo.get_nodes_for_npc(npc_id)

    node_dtos = [
        DialogueNodeReadDTO(
            id=node.id,
            npc_id=node.npc_id,
            node_key=node.node_key,
            text=node.text,
            is_root=node.is_root,
            condition=node.condition,
            sort_order=node.sort_order,
            choices=[DialogueChoiceReadDTO.model_validate(c) for c in node.choices],
            created_at=node.created_at,
            updated_at=node.updated_at,
        )
        for node in nodes
    ]

    return DialogueTreeReadDTO(npc_id=npc_id, nodes=node_dtos)


def _evaluate_condition(
    condition: dict[str, Any] | None,
    time_period: TimePeriod | None,
    player_level: int | None,
) -> bool:
    if condition is None:
        return True

    if "quest_id" in condition or "quest_status" in condition:
        return False

    if "time_period" in condition and (time_period is None or condition["time_period"] != time_period):
        return False

    return not ("min_level" in condition and (player_level is None or player_level < condition["min_level"]))


async def _build_node_response(
    node: DialogueNode,
    all_nodes: list[DialogueNode],
) -> DialogueNodeResponseDTO:
    # Build id -> node_key mapping for to_node_key resolution
    id_to_key: dict[object, str] = {n.id: n.node_key for n in all_nodes}

    choices = sorted(node.choices, key=lambda c: c.sort_order)
    choice_dtos = [
        DialogueChoiceResponseDTO(
            to_node_key=id_to_key.get(choice.to_node_id) if choice.to_node_id else None,
            label=choice.label,
            sort_order=choice.sort_order,
        )
        for choice in choices
    ]

    return DialogueNodeResponseDTO(
        node_key=node.node_key,
        text=node.text,
        choices=choice_dtos,
    )


async def get_dialogue_root(
    session: "AsyncSession",
    npc_id: "uuid.UUID",
    time_period: TimePeriod | None = None,
    player_level: int | None = None,
) -> DialogueNodeResponseDTO:
    npc_repo = NPCRepository(session)
    npc = await npc_repo.get_by_id_or_raise(npc_id, "NPC not found")
    if not npc.is_active:
        msg = "NPC not found"
        raise NotFoundError(msg)

    node_repo = DialogueNodeRepository(session)
    root_nodes = await node_repo.get_root_nodes_for_npc(npc_id)

    if not root_nodes:
        msg = "NPC has no dialogue"
        raise NotFoundError(msg)

    # Load all nodes for id->key mapping
    all_nodes = await node_repo.get_nodes_for_npc(npc_id)

    # Try conditional roots first (sorted by sort_order)
    fallback = None
    for node in root_nodes:
        if node.condition is None:
            if fallback is None:
                fallback = node
            continue
        if _evaluate_condition(node.condition, time_period, player_level):
            return await _build_node_response(node, all_nodes)

    # Fallback to unconditional root (BR-NPC-012)
    if fallback is not None:
        return await _build_node_response(fallback, all_nodes)

    msg = "No matching dialogue root found"
    raise NotFoundError(msg)


async def choose_dialogue(
    session: "AsyncSession",
    npc_id: "uuid.UUID",
    node_key: str,
) -> DialogueNodeResponseDTO:
    npc_repo = NPCRepository(session)
    npc = await npc_repo.get_by_id_or_raise(npc_id, "NPC not found")
    if not npc.is_active:
        msg = "NPC not found"
        raise NotFoundError(msg)

    node_repo = DialogueNodeRepository(session)
    node = await node_repo.get_by_npc_and_key(npc_id, node_key)
    if node is None:
        msg = f"Dialogue node '{node_key}' not found"
        raise NotFoundError(msg)

    # Load all nodes for id->key mapping
    all_nodes = await node_repo.get_nodes_for_npc(npc_id)

    return await _build_node_response(node, all_nodes)
