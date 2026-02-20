import uuid

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.characters.constants import Direction
from src.modules.characters.dto import (
    PlayerCharacterCreateDTO,
    PlayerCharacterPublicDTO,
    PlayerCharacterReadDTO,
    PlayerCharacterUpdateDTO,
)
from src.modules.characters.models import PlayerCharacter
from src.modules.characters.repositories import PlayerCharacterRepository
from src.modules.maps.repositories import MapRepository


class PlayerCharacterService:
    def __init__(
        self,
        character_repo: PlayerCharacterRepository,
        map_repo: MapRepository,
    ) -> None:
        self._character_repo = character_repo
        self._map_repo = map_repo

    async def create(self, user_id: str, data: PlayerCharacterCreateDTO) -> PlayerCharacterReadDTO:
        existing = await self._character_repo.get_by_user_id(user_id)
        if existing is not None:
            msg = "User already has a character"
            raise ConflictError(msg)

        display_name = data.display_name.strip()
        if not display_name:
            display_name = f"Player_{user_id[:8]}"

        existing_name = await self._character_repo.get_by_display_name(display_name)
        if existing_name is not None:
            msg = "Display name already taken"
            raise ConflictError(msg)

        default_map = await self._map_repo.get_default()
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
        return await self._character_repo.save(character)

    async def get_my_character(self, user_id: str) -> PlayerCharacterReadDTO:
        instance = await self._character_repo.get_by_user_id(user_id)
        if instance is None:
            msg = "Character not found"
            raise NotFoundError(msg)
        return PlayerCharacterReadDTO.model_validate(instance)

    async def update(self, user_id: str, data: PlayerCharacterUpdateDTO) -> PlayerCharacterReadDTO:
        instance = await self._character_repo.get_by_user_id(user_id)
        if instance is None:
            msg = "Character not found"
            raise NotFoundError(msg)

        update_data = data.model_dump(exclude_unset=True)

        if "display_name" in update_data and update_data["display_name"] is not None:
            new_name = update_data["display_name"].strip()
            if new_name and new_name != instance.display_name:
                existing = await self._character_repo.get_by_display_name(new_name)
                if existing is not None:
                    msg = "Display name already taken"
                    raise ConflictError(msg)
                update_data["display_name"] = new_name

        for field, value in update_data.items():
            setattr(instance, field, value)

        return await self._character_repo.save(instance)

    async def get_by_id(self, character_id: uuid.UUID) -> PlayerCharacterReadDTO:
        instance = await self._character_repo.get_by_id(character_id)
        if instance is None:
            msg = "Character not found"
            raise NotFoundError(msg)
        return PlayerCharacterReadDTO.model_validate(instance)

    async def get_public(self, character_id: uuid.UUID) -> PlayerCharacterPublicDTO:
        instance = await self._character_repo.get_by_id(character_id)
        if instance is None:
            msg = "Character not found"
            raise NotFoundError(msg)
        return PlayerCharacterPublicDTO.model_validate(instance)

    async def get_paginated(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[PlayerCharacterReadDTO]:
        return await self._character_repo.get_paginated(limit=limit, offset=offset)

    async def update_position(
        self,
        character_id: uuid.UUID,
        x: int,
        y: int,
        direction: Direction,
    ) -> None:
        instance = await self._character_repo.get_by_id(character_id)
        if instance is None:
            msg = "Character not found"
            raise NotFoundError(msg)

        if instance.current_map_id is not None:
            current_map = await self._map_repo.get_by_id(instance.current_map_id)
            if current_map is not None and not (0 <= x < current_map.width and 0 <= y < current_map.height):
                msg = f"Position ({x}, {y}) is out of map bounds ({current_map.width}x{current_map.height})"
                raise ValidationError(msg)

        instance.x = x
        instance.y = y
        instance.direction = direction.value
        await self._character_repo.save(instance)
