from sqlalchemy import select

from src.core.types.repositories import BaseRepository
from src.modules.items.dto import ItemTemplateCreateDTO, ItemTemplateReadDTO
from src.modules.items.models import ItemTemplate


class ItemTemplateRepository(
    BaseRepository[ItemTemplate, ItemTemplateCreateDTO, ItemTemplateReadDTO],
):
    _model = ItemTemplate
    _create_dto = ItemTemplateCreateDTO
    _read_dto = ItemTemplateReadDTO
    _default_order_by = (ItemTemplate.created_at,)

    async def get_by_slug(self, slug: str) -> ItemTemplate | None:
        query = select(ItemTemplate).where(ItemTemplate.slug == slug)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()
