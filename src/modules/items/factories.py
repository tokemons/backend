from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.items.repositories import ItemTemplateRepository
from src.modules.items.services import ItemTemplateService


def create_item_service(session: AsyncSession) -> ItemTemplateService:
    return ItemTemplateService(
        item_repo=ItemTemplateRepository(session),
    )
