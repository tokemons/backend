from typing import TYPE_CHECKING

from src.config import settings
from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.characters.dto import (
    PlayerCharacterCreateDTO,
    PlayerCharacterPublicDTO,
    PlayerCharacterReadDTO,
    PlayerCharacterUpdateDTO,
)
from src.modules.characters.models import PlayerCharacter
from src.modules.characters.repositories import PlayerCharacterRepository
from src.modules.maps.repositories import MapRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.types.repositories import PaginatedResult
    from src.modules.auth.models import User
    from src.modules.characters.constants import Direction


async def get_character_for_user(session: "AsyncSession", user: "User") -> PlayerCharacter:
    """Resolve User → PlayerCharacter via wallet public_key."""
    if user.public_key is None:
        msg = "Wallet authentication required"
        raise ValidationError(msg)
    repo = PlayerCharacterRepository(session)
    character = await repo.get_by_user_id(user.public_key)
    if character is None:
        msg = "Character not found"
        raise NotFoundError(msg)
    return character


async def create_character(
    session: AsyncSession, user_id: str, data: PlayerCharacterCreateDTO
) -> PlayerCharacterReadDTO:
    character_repo = PlayerCharacterRepository(session)
    map_repo = MapRepository(session)

    existing = await character_repo.get_by_user_id(user_id)
    if existing is not None:
        msg = "User already has a character"
        raise ConflictError(msg)

    display_name = data.display_name.strip()
    if not display_name:
        display_name = f"Player_{user_id[:8]}"

    existing_name = await character_repo.get_by_display_name(display_name)
    if existing_name is not None:
        msg = "Display name already taken"
        raise ConflictError(msg)

    default_map = await map_repo.get_default()
    current_map_id: uuid.UUID | None = None
    spawn_x = 0
    spawn_y = 0

    if default_map is not None:
        current_map_id = default_map.id
        spawn_x = default_map.default_spawn_x
        spawn_y = default_map.default_spawn_y

    character = PlayerCharacter(
        user_id=user_id,
        display_name=display_name,
        current_map_id=current_map_id,
        x=spawn_x,
        y=spawn_y,
    )
    result = await character_repo.save(character)

    # Grant starting currency (lazy import to avoid circular dependency)
    from src.modules.currency.dto import CurrencyOperationDTO
    from src.modules.currency.services import credit as currency_credit

    await currency_credit(
        session,
        CurrencyOperationDTO(
            character_id=result.id,
            currency_code="GOLD",
            amount=settings.economy.starting_gold,
            reason="CHARACTER_CREATION",
        ),
    )
    await currency_credit(
        session,
        CurrencyOperationDTO(
            character_id=result.id,
            currency_code="TOKECOIN",
            amount=settings.economy.starting_tokecoin,
            reason="CHARACTER_CREATION",
        ),
    )

    return result


async def get_my_character(session: AsyncSession, user_id: str) -> PlayerCharacterReadDTO:
    repo = PlayerCharacterRepository(session)
    instance = await repo.get_by_user_id(user_id)
    if instance is None:
        msg = "Character not found"
        raise NotFoundError(msg)
    return PlayerCharacterReadDTO.model_validate(instance)


async def update_character(
    session: AsyncSession, user_id: str, data: PlayerCharacterUpdateDTO
) -> PlayerCharacterReadDTO:
    repo = PlayerCharacterRepository(session)
    instance = await repo.get_by_user_id(user_id)
    if instance is None:
        msg = "Character not found"
        raise NotFoundError(msg)

    update_data = data.model_dump(exclude_unset=True)

    if "display_name" in update_data and update_data["display_name"] is not None:
        new_name = update_data["display_name"].strip()
        if new_name and new_name != instance.display_name:
            existing = await repo.get_by_display_name(new_name)
            if existing is not None:
                msg = "Display name already taken"
                raise ConflictError(msg)
            update_data["display_name"] = new_name

    # Manual loop instead of apply_update: display_name may be mutated (strip) above
    for field, value in update_data.items():
        setattr(instance, field, value)

    return await repo.save(instance)


async def get_character_by_id(session: AsyncSession, character_id: uuid.UUID) -> PlayerCharacterReadDTO:
    repo = PlayerCharacterRepository(session)
    instance = await repo.get_by_id_or_raise(character_id, "Character not found")
    return PlayerCharacterReadDTO.model_validate(instance)


async def get_public_profile(session: AsyncSession, character_id: uuid.UUID) -> PlayerCharacterPublicDTO:
    repo = PlayerCharacterRepository(session)
    instance = await repo.get_by_id_or_raise(character_id, "Character not found")
    return PlayerCharacterPublicDTO.model_validate(instance)


async def get_characters_paginated(
    session: AsyncSession,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[PlayerCharacterReadDTO]:
    repo = PlayerCharacterRepository(session)
    return await repo.get_paginated(limit=limit, offset=offset)


async def update_position(
    session: AsyncSession,
    character_id: uuid.UUID,
    x: int,
    y: int,
    direction: Direction,
) -> None:
    character_repo = PlayerCharacterRepository(session)
    map_repo = MapRepository(session)

    instance = await character_repo.get_by_id_or_raise(character_id, "Character not found")

    if instance.current_map_id is not None:
        current_map = await map_repo.get_by_id(instance.current_map_id)
        if current_map is not None and not (0 <= x < current_map.width and 0 <= y < current_map.height):
            msg = f"Position ({x}, {y}) is out of map bounds ({current_map.width}x{current_map.height})"
            raise ValidationError(msg)

    instance.x = x
    instance.y = y
    instance.direction = direction
    await character_repo.save(instance)
