from typing import TYPE_CHECKING

from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.npcs.dto import (
    DialogueChoiceCreateDTO,
    DialogueChoiceReadDTO,
    DialogueNodeCreateDTO,
    DialogueNodeReadDTO,
    NPCCreateDTO,
    NPCReadDTO,
)
from src.modules.npcs.models import NPC, DialogueChoice, DialogueNode

if TYPE_CHECKING:
    import uuid


class NPCRepository(
    BaseRepository[NPC, NPCCreateDTO, NPCReadDTO],
):
    _model = NPC
    _create_dto = NPCCreateDTO
    _read_dto = NPCReadDTO
    _default_order_by = (NPC.created_at,)

    async def get_by_slug(self, slug: str) -> NPC | None:
        query = select(NPC).where(NPC.slug == slug)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_active_npcs_for_map(
        self,
        map_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[NPCReadDTO]:
        count_query = select(func.count()).select_from(NPC).where(NPC.map_id == map_id, NPC.is_active.is_(True))
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(NPC)
            .where(NPC.map_id == map_id, NPC.is_active.is_(True))
            .order_by(NPC.created_at)
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [NPCReadDTO.model_validate(n) for n in result.scalars().all()]

        return PaginatedResult(items=items, total=total)

    async def get_all_npcs_for_map(
        self,
        map_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[NPCReadDTO]:
        count_query = select(func.count()).select_from(NPC).where(NPC.map_id == map_id)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = select(NPC).where(NPC.map_id == map_id).order_by(NPC.created_at).limit(limit).offset(offset)
        result = await self._session.execute(query)
        items = [NPCReadDTO.model_validate(n) for n in result.scalars().all()]

        return PaginatedResult(items=items, total=total)


class DialogueNodeRepository(
    BaseRepository[DialogueNode, DialogueNodeCreateDTO, DialogueNodeReadDTO],
):
    _model = DialogueNode
    _create_dto = DialogueNodeCreateDTO
    _read_dto = DialogueNodeReadDTO

    async def get_nodes_for_npc(self, npc_id: uuid.UUID) -> list[DialogueNode]:
        query = (
            select(DialogueNode)
            .options(selectinload(DialogueNode.choices))
            .where(DialogueNode.npc_id == npc_id)
            .order_by(DialogueNode.sort_order)
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_root_nodes_for_npc(self, npc_id: uuid.UUID) -> list[DialogueNode]:
        query = (
            select(DialogueNode)
            .options(selectinload(DialogueNode.choices))
            .where(DialogueNode.npc_id == npc_id, DialogueNode.is_root.is_(True))
            .order_by(DialogueNode.sort_order)
        )
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_by_npc_and_key(self, npc_id: uuid.UUID, node_key: str) -> DialogueNode | None:
        query = (
            select(DialogueNode)
            .options(selectinload(DialogueNode.choices))
            .where(DialogueNode.npc_id == npc_id, DialogueNode.node_key == node_key)
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def delete_all_for_npc(self, npc_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(DialogueNode).where(DialogueNode.npc_id == npc_id),
        )
        await self._session.flush()


class DialogueChoiceRepository(
    BaseRepository[DialogueChoice, DialogueChoiceCreateDTO, DialogueChoiceReadDTO],
):
    _model = DialogueChoice
    _create_dto = DialogueChoiceCreateDTO
    _read_dto = DialogueChoiceReadDTO
