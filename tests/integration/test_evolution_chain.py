import uuid
from typing import TYPE_CHECKING

from fastapi import status

from src.modules.creature_species.models import CreatureSpecies
from src.modules.evolution.models import EvolutionTrigger

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession


async def _create_species(
    session: "AsyncSession",
    slug: str,
    name: str,
    tokedex_number: int,
) -> CreatureSpecies:
    species = CreatureSpecies(
        id=uuid.uuid4(),
        slug=slug,
        name=name,
        tokedex_number=tokedex_number,
        description=None,
        base_hp=45,
        base_attack=49,
        base_defense=49,
        base_special_attack=65,
        base_special_defense=65,
        base_speed=45,
        base_experience_yield=64,
        ev_hp=0,
        ev_attack=0,
        ev_defense=0,
        ev_special_attack=1,
        ev_special_defense=0,
        ev_speed=0,
        primary_type="grass",
        catch_rate=45,
        egg_groups=["monster"],
        gender_ratio=87,
        hatch_steps=5120,
    )
    session.add(species)
    await session.flush()
    return species


async def _create_trigger(
    session: "AsyncSession",
    from_id: uuid.UUID,
    to_id: uuid.UUID,
    trigger_type: str = "level",
    trigger_value: int | None = 16,
) -> EvolutionTrigger:
    trigger = EvolutionTrigger(
        id=uuid.uuid4(),
        from_species_id=from_id,
        to_species_id=to_id,
        trigger_type=trigger_type,
        trigger_value=trigger_value,
    )
    session.add(trigger)
    await session.flush()
    return trigger


async def test_evolution_chain_public_no_auth(api_client: "AsyncClient", session: "AsyncSession") -> None:
    species = await _create_species(session, "ditto-ec", "Ditto", 9001)
    api_client.cookies = {}
    response = await api_client.get(f"/v1/creatures/species/{species.id}/evolution-chain")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["root"]["slug"] == "ditto-ec"
    assert data["root"]["is_queried"] is True
    assert data["root"]["evolutions"] == []


async def test_evolution_chain_not_found(api_client: "AsyncClient") -> None:
    api_client.cookies = {}
    response = await api_client.get(f"/v1/creatures/species/{uuid.uuid4()}/evolution-chain")
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_evolution_chain_linear(api_client: "AsyncClient", session: "AsyncSession") -> None:
    bulba = await _create_species(session, "bulba-ec", "Bulbasaur", 9101)
    ivy = await _create_species(session, "ivy-ec", "Ivysaur", 9102)
    venu = await _create_species(session, "venu-ec", "Venusaur", 9103)

    await _create_trigger(session, bulba.id, ivy.id, trigger_value=16)
    await _create_trigger(session, ivy.id, venu.id, trigger_value=32)

    api_client.cookies = {}
    response = await api_client.get(f"/v1/creatures/species/{ivy.id}/evolution-chain")
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    root = data["root"]
    assert root["slug"] == "bulba-ec"
    assert root["is_queried"] is False
    assert root["trigger"] is None

    assert len(root["evolutions"]) == 1
    mid = root["evolutions"][0]
    assert mid["slug"] == "ivy-ec"
    assert mid["is_queried"] is True
    assert mid["trigger"]["trigger_value"] == 16

    assert len(mid["evolutions"]) == 1
    final = mid["evolutions"][0]
    assert final["slug"] == "venu-ec"
    assert final["is_queried"] is False
    assert final["trigger"]["trigger_value"] == 32
    assert final["evolutions"] == []


async def test_evolution_chain_branching(api_client: "AsyncClient", session: "AsyncSession") -> None:
    eevee = await _create_species(session, "eevee-ec", "Eevee", 9201)
    vaporeon = await _create_species(session, "vaporeon-ec", "Vaporeon", 9202)
    jolteon = await _create_species(session, "jolteon-ec", "Jolteon", 9203)

    await _create_trigger(session, eevee.id, vaporeon.id, trigger_type="item")
    await _create_trigger(session, eevee.id, jolteon.id, trigger_type="item")

    api_client.cookies = {}
    response = await api_client.get(f"/v1/creatures/species/{eevee.id}/evolution-chain")
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    root = data["root"]
    assert root["slug"] == "eevee-ec"
    assert root["is_queried"] is True
    assert len(root["evolutions"]) == 2

    evo_slugs = {e["slug"] for e in root["evolutions"]}
    assert evo_slugs == {"vaporeon-ec", "jolteon-ec"}
    for evo in root["evolutions"]:
        assert evo["trigger"]["trigger_type"] == "item"
        assert evo["evolutions"] == []
