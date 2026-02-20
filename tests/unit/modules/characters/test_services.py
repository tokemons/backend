import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.auth.models import User
from src.modules.characters.constants import Direction
from src.modules.characters.dto import (
    PlayerCharacterCreateDTO,
    PlayerCharacterPublicDTO,
    PlayerCharacterReadDTO,
    PlayerCharacterUpdateDTO,
)
from src.modules.characters.factories import create_character_service
from src.modules.characters.models import PlayerCharacter
from src.modules.maps.models import Map

# ── Helpers ───────────────────────────────────────────────


async def _seed_user(session: AsyncSession, public_key: str) -> User:
    user = User(public_key=public_key, wallet_addresses=[])
    session.add(user)
    await session.flush()
    return user


async def _seed_default_map(session: AsyncSession) -> Map:
    default_map = Map(
        slug="starter-town",
        name="Starter Town",
        tiled_map_path="maps/starter.tmx",
        width=20,
        height=20,
        default_spawn_x=10,
        default_spawn_y=10,
        is_default=True,
    )
    session.add(default_map)
    await session.flush()
    return default_map


async def _seed_character(
    session: AsyncSession,
    user_id: str,
    display_name: str = "ExistingHero",
    map_id: uuid.UUID | None = None,
    *,
    create_user: bool = True,
) -> PlayerCharacter:
    if create_user:
        await _seed_user(session, user_id)
    char = PlayerCharacter(
        user_id=user_id,
        display_name=display_name,
        current_map_id=map_id,
        x=0,
        y=0,
    )
    session.add(char)
    await session.flush()
    return char


# ── Test 1: Create Happy Path ────────────────────────────


async def test_create_character_happy_path(session: AsyncSession) -> None:
    """Creates character with default map spawn position."""
    default_map = await _seed_default_map(session)
    user_id = "a" * 64
    await _seed_user(session, user_id)
    service = create_character_service(session)

    data = PlayerCharacterCreateDTO(display_name="Hero")
    result = await service.create(user_id, data)

    assert isinstance(result, PlayerCharacterReadDTO)
    assert result.display_name == "Hero"
    assert result.user_id == user_id
    assert result.current_map_id == default_map.id
    assert result.x == 10
    assert result.y == 10
    assert result.direction == "down"


# ── Test 2: One Character Per User ───────────────────────


async def test_create_character_one_per_user(session: AsyncSession) -> None:
    """ConflictError when user already has a character."""
    await _seed_default_map(session)
    user_id = "b" * 64
    await _seed_character(session, user_id=user_id)

    service = create_character_service(session)
    data = PlayerCharacterCreateDTO(display_name="AnotherHero")

    with pytest.raises(ConflictError, match="User already has a character"):
        await service.create(user_id, data)


# ── Test 3: Unique Display Name ──────────────────────────


async def test_create_character_unique_name(session: AsyncSession) -> None:
    """ConflictError when display_name already taken by another character."""
    await _seed_default_map(session)
    await _seed_character(session, user_id="c" * 64, display_name="TakenName")

    new_user_id = "d" * 64
    await _seed_user(session, new_user_id)
    service = create_character_service(session)
    data = PlayerCharacterCreateDTO(display_name="TakenName")

    with pytest.raises(ConflictError, match="Display name already taken"):
        await service.create(new_user_id, data)


# ── Test 4: Auto-Generated Name ─────────────────────────


async def test_auto_generated_name(session: AsyncSession) -> None:
    """When display_name is empty, auto-generate Player_{user_id[:8]}."""
    await _seed_default_map(session)
    user_id = "abc12345def67890" + "0" * 48
    await _seed_user(session, user_id)
    service = create_character_service(session)
    data = PlayerCharacterCreateDTO(display_name="")
    result = await service.create(user_id, data)

    assert result.display_name == "Player_abc12345"


# ── Test 5: Get My Character ────────────────────────────


async def test_get_my_character(session: AsyncSession) -> None:
    """Returns character DTO by user_id."""
    user_id = "e" * 64
    await _seed_character(session, user_id=user_id, display_name="MyHero")

    service = create_character_service(session)
    result = await service.get_my_character(user_id)

    assert result is not None
    assert result.display_name == "MyHero"
    assert result.user_id == user_id


# ── Test 6: Get My Character Not Found ───────────────────


async def test_get_my_character_not_found(session: AsyncSession) -> None:
    """Raises NotFoundError when no character for user."""
    service = create_character_service(session)

    with pytest.raises(NotFoundError, match="Character not found"):
        await service.get_my_character("f" * 64)


# ── Test 7: Update Character ────────────────────────────


async def test_update_character(session: AsyncSession) -> None:
    """Updates display_name."""
    user_id = "g" * 64
    await _seed_character(session, user_id=user_id, display_name="OldName")

    service = create_character_service(session)
    data = PlayerCharacterUpdateDTO(display_name="NewName")
    result = await service.update(user_id, data)

    assert result.display_name == "NewName"


# ── Test 8: Update Display Name Uniqueness ───────────────


async def test_update_display_name_uniqueness(session: AsyncSession) -> None:
    """Validates display_name uniqueness on update."""
    await _seed_character(session, user_id="h" * 64, display_name="TakenUpdate")

    user_id = "i" * 64
    await _seed_character(session, user_id=user_id, display_name="MyName")

    service = create_character_service(session)
    data = PlayerCharacterUpdateDTO(display_name="TakenUpdate")

    with pytest.raises(ConflictError, match="Display name already taken"):
        await service.update(user_id, data)


# ── Test 9: Update Character Not Found ───────────────────


async def test_update_character_not_found(session: AsyncSession) -> None:
    """NotFoundError when no character for user."""
    service = create_character_service(session)
    data = PlayerCharacterUpdateDTO(display_name="Whatever")

    with pytest.raises(NotFoundError, match="Character not found"):
        await service.update("j" * 64, data)


# ── Test 10: Get By ID ──────────────────────────────────


async def test_get_by_id(session: AsyncSession) -> None:
    """Returns character by UUID."""
    user_id = "k" * 64
    char = await _seed_character(session, user_id=user_id, display_name="ByIdHero")

    service = create_character_service(session)
    result = await service.get_by_id(char.id)

    assert result.id == char.id
    assert result.display_name == "ByIdHero"


# ── Test 11: Get Public ─────────────────────────────────


async def test_get_public(session: AsyncSession) -> None:
    """Returns limited public data without user_id."""
    user_id = "l" * 64
    char = await _seed_character(session, user_id=user_id, display_name="PublicHero")

    service = create_character_service(session)
    result = await service.get_public(char.id)

    assert isinstance(result, PlayerCharacterPublicDTO)
    assert result.display_name == "PublicHero"
    assert not hasattr(result, "user_id") or "user_id" not in result.model_fields


# ── Test 12: Update Position ────────────────────────────


async def test_update_position(session: AsyncSession) -> None:
    """Updates x, y, direction correctly."""
    default_map = await _seed_default_map(session)
    user_id = "m" * 64
    char = await _seed_character(
        session,
        user_id=user_id,
        display_name="PosHero",
        map_id=default_map.id,
    )

    service = create_character_service(session)
    await service.update_position(char.id, x=5, y=10, direction=Direction.UP)

    updated = await service.get_by_id(char.id)
    assert updated.x == 5
    assert updated.y == 10
    assert updated.direction == "up"


# ── Test 13: Update Position Out of Bounds ───────────────


async def test_update_position_out_of_bounds(session: AsyncSession) -> None:
    """ValidationError when position outside map bounds."""
    default_map = await _seed_default_map(session)
    user_id = "n" * 64
    char = await _seed_character(
        session,
        user_id=user_id,
        display_name="OobHero",
        map_id=default_map.id,
    )

    service = create_character_service(session)

    with pytest.raises(ValidationError, match="out of map bounds"):
        await service.update_position(char.id, x=25, y=10, direction=Direction.UP)
