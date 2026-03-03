import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.maps.models import Map
from tests.integration.conftest import create_jwt_service

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession

# ── Helpers ───────────────────────────────────────────────


async def _create_user_with_permissions(
    session: AsyncSession,
    *,
    permission_slugs: list[str],
    role_slug: str = "player",
    public_key: str | None = None,
) -> tuple[User, list[str]]:
    user = User(
        id=uuid.uuid4(),
        public_key=public_key,
        wallet_addresses=[],
    )
    session.add(user)
    await session.flush()

    role = Role(id=uuid.uuid4(), slug=role_slug, name=role_slug.title())
    session.add(role)
    await session.flush()

    for slug in permission_slugs:
        perm = Permission(id=uuid.uuid4(), slug=slug, name=slug)
        session.add(perm)
        await session.flush()
        session.add(RolePermission(role_id=role.id, permission_id=perm.id))

    session.add(UserRole(user_id=user.id, role_id=role.id))
    await session.flush()
    await session.refresh(user)
    return user, permission_slugs


def _auth_cookies(user_id: uuid.UUID, permissions: list[str]) -> dict[str, str]:
    jwt_service = create_jwt_service()
    token = jwt_service.create_access_token(user_id, permissions)
    return {"access_token": token}


@pytest.fixture(autouse=True)
async def _seed_player_role(session: AsyncSession) -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


@pytest.fixture(autouse=True)
async def _default_map(session: AsyncSession) -> None:
    m = Map(
        slug="starter-town",
        name="Starter Town",
        tiled_map_path="maps/starter.tmx",
        width=20,
        height=20,
        default_spawn_x=10,
        default_spawn_y=10,
        is_default=True,
    )
    session.add(m)
    await session.flush()


@pytest.fixture
async def player_client(
    api_client: AsyncClient,
    session: AsyncSession,
) -> AsyncClient:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="curr_player",
        public_key="c" * 64,
    )
    api_client.cookies = _auth_cookies(user.id, perms)
    return api_client


@pytest.fixture
async def player_with_character(
    player_client: AsyncClient,
) -> AsyncClient:
    """Creates a character (which also creates starting currency)."""
    response = await player_client.post(
        "/v1/characters/me",
        json={"display_name": "CurrencyHero"},
    )
    assert response.status_code == status.HTTP_201_CREATED
    return player_client


# ── Test 11: Character creation starting balances ─────────


async def test_character_creation_starting_balances(
    player_with_character: AsyncClient,
) -> None:
    """Creating a character grants starting GOLD and TOKECOIN balances."""
    response = await player_with_character.get("/v1/currency/balance")
    assert response.status_code == status.HTTP_200_OK

    balances = {b["currency_code"]: b["balance"] for b in response.json()["balances"]}
    assert "GOLD" in balances
    assert "TOKECOIN" in balances
    assert balances["GOLD"] > 0
    assert balances["TOKECOIN"] > 0


# ── Test 12: Get all balances endpoint ────────────────────


async def test_get_all_balances_endpoint(
    player_with_character: AsyncClient,
) -> None:
    """GET /v1/currency/balance returns all balances."""
    response = await player_with_character.get("/v1/currency/balance")
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert "balances" in data
    assert isinstance(data["balances"], list)
    assert len(data["balances"]) >= 2


# ── Test 13: Get single balance endpoint ──────────────────


async def test_get_single_balance_endpoint(
    player_with_character: AsyncClient,
) -> None:
    """GET /v1/currency/balance/{code} returns balance for specific currency."""
    response = await player_with_character.get("/v1/currency/balance/GOLD")
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert data["currency_code"] == "GOLD"
    assert data["balance"] > 0


# ── Test 14: Transaction history paginated ────────────────


async def test_transaction_history_paginated(
    player_with_character: AsyncClient,
) -> None:
    """GET /v1/currency/history returns paginated transaction list."""
    response = await player_with_character.get(
        "/v1/currency/history",
        params={"currency_code": "GOLD", "limit": 10, "offset": 0},
    )
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] >= 1
    assert len(data["items"]) >= 1
    assert data["items"][0]["reason"] == "CHARACTER_CREATION"
