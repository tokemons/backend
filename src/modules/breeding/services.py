import random
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select

from src.config import settings
from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.breeding.constants import (
    COOLDOWN_BY_GENERATION,
    DEFAULT_COOLDOWN_SECONDS,
    BreedingRequestStatus,
    EggGroup,
)
from src.modules.breeding.dto import (
    BreedingFeeRowDTO,
    BreedingFeeTableDTO,
    BreedingRequestCreateDTO,
    BreedingRequestReadDTO,
    CompatibilityResultDTO,
    EggCreateDTO,
    EggReadDTO,
    HatchResultDTO,
)
from src.modules.breeding.repositories import BreedingRequestRepository, EggRepository
from src.modules.creature_species.repositories import CreatureSpeciesRepository
from src.modules.currency.dto import CurrencyOperationDTO
from src.modules.currency.services import debit
from src.modules.player_creatures.constants import HAPPINESS_HATCHED, MAX_BREED_COUNT, MAX_PARTY_SIZE
from src.modules.player_creatures.dto import PartySlotCreateDTO, PlayerCreatureCreateDTO, PlayerCreatureReadDTO
from src.modules.player_creatures.models import CreatureBreedingInfo
from src.modules.player_creatures.repositories import PartySlotRepository, PlayerCreatureRepository
from src.modules.player_creatures.services import _pick_random_nature, _roll_ivs, _roll_shiny, calculate_all_stats

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.types.repositories import PaginatedResult
    from src.modules.creature_species.models import CreatureSpecies
    from src.modules.player_creatures.models import PlayerCreature


# ── Data classes ────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class _BreedPair:
    creature1: "PlayerCreature"
    creature2: "PlayerCreature"
    species1: "CreatureSpecies"
    species2: "CreatureSpecies"
    info1: CreatureBreedingInfo
    info2: CreatureBreedingInfo


# ── Pure helpers ────────────────────────────────────────


def _get_cooldown_seconds(generation: int) -> int:
    return COOLDOWN_BY_GENERATION.get(generation, DEFAULT_COOLDOWN_SECONDS)


def _check_egg_group_compatibility(
    species1: "CreatureSpecies",
    species2: "CreatureSpecies",
    creature1: "PlayerCreature",
    creature2: "PlayerCreature",
) -> tuple[bool, str]:
    """BR-BRD-002..005: Egg group and gender checks."""
    egg_groups1: list[str] = species1.egg_groups or []
    egg_groups2: list[str] = species2.egg_groups or []

    if EggGroup.UNDISCOVERED in egg_groups1 or EggGroup.UNDISCOVERED in egg_groups2:
        return False, "Creatures in the undiscovered egg group cannot breed"

    is_ditto1 = EggGroup.DITTO in egg_groups1
    is_ditto2 = EggGroup.DITTO in egg_groups2

    if is_ditto1 and is_ditto2:
        return False, "Two Ditto cannot breed with each other"

    if not is_ditto1 and not is_ditto2:
        if creature1.gender == creature2.gender:
            return False, "Creatures must be of opposite genders to breed"
        if creature1.gender not in ("male", "female") or creature2.gender not in ("male", "female"):
            return False, "Genderless creatures can only breed with Ditto"
        if not (set(egg_groups1) & set(egg_groups2)):
            return False, "Creatures share no egg group"

    return True, "Compatible"


def _check_breeding_info(
    info1: CreatureBreedingInfo,
    info2: CreatureBreedingInfo,
) -> tuple[bool, str]:
    """BR-BRD-006..008: Breed count, pending, cooldown checks."""
    if info1.breed_count >= MAX_BREED_COUNT:
        return False, f"First parent has reached the breed limit ({MAX_BREED_COUNT})"
    if info2.breed_count >= MAX_BREED_COUNT:
        return False, f"Second parent has reached the breed limit ({MAX_BREED_COUNT})"

    if info1.pending_breed:
        return False, "First parent has a pending breed request"
    if info2.pending_breed:
        return False, "Second parent has a pending breed request"

    now = datetime.now(UTC)
    for idx, info in enumerate([info1, info2], 1):
        if info.last_breed_time is not None:
            cooldown = _get_cooldown_seconds(info.generation)
            elapsed = (now - info.last_breed_time).total_seconds()
            if elapsed < cooldown:
                remaining = int(cooldown - elapsed)
                return False, f"Parent {idx} is on cooldown ({remaining}s remaining)"

    return True, "Compatible"


def _can_breed_pair(
    creature1: "PlayerCreature",
    creature2: "PlayerCreature",
    species1: "CreatureSpecies",
    species2: "CreatureSpecies",
    info1: CreatureBreedingInfo,
    info2: CreatureBreedingInfo,
) -> tuple[bool, str]:
    if creature1.id == creature2.id:
        return False, "Cannot breed a creature with itself"

    ok, reason = _check_egg_group_compatibility(species1, species2, creature1, creature2)
    if not ok:
        return False, reason

    return _check_breeding_info(info1, info2)


def _determine_offspring_species_id(
    species1: "CreatureSpecies",
    species2: "CreatureSpecies",
    creature1: "PlayerCreature",
    creature2: "PlayerCreature",  # noqa: ARG001  — kept for symmetry with creature1
) -> "uuid.UUID":
    """BR-BRD-009: Determine offspring species.

    If one parent is Ditto, offspring is the non-Ditto species.
    Otherwise, offspring is the female parent's species.
    """
    egg_groups1: list[str] = species1.egg_groups or []
    egg_groups2: list[str] = species2.egg_groups or []

    is_ditto1 = EggGroup.DITTO in egg_groups1
    is_ditto2 = EggGroup.DITTO in egg_groups2

    if is_ditto1 and not is_ditto2:
        return species2.id
    if is_ditto2 and not is_ditto1:
        return species1.id

    # Both non-ditto: offspring is female parent's species
    if creature1.gender == "female":
        return species1.id
    return species2.id


def _calculate_on_chain_fee(breed_count1: int, breed_count2: int) -> int:
    """BR-BRD-012: On-chain fee doubles with each breed of the more-bred parent."""
    max_count = max(breed_count1, breed_count2)
    base: int = settings.ton.base_breeding_fee_nanoton
    multiplier: int = 2**max_count
    return base * multiplier


_GENDER_RATIO_ALWAYS_FEMALE = 8


def _determine_gender(gender_ratio: int | None) -> str | None:
    """BR-BRD-016: Determine gender from species gender_ratio.

    gender_ratio: None=genderless, 0=always male, 8=always female,
    1-7 = female probability out of 8.
    """
    if gender_ratio is None:
        return None
    if gender_ratio == 0:
        return "male"
    if gender_ratio >= _GENDER_RATIO_ALWAYS_FEMALE:
        return "female"
    # ratio/8 chance of female
    return "female" if random.randint(1, _GENDER_RATIO_ALWAYS_FEMALE) <= gender_ratio else "male"  # noqa: S311


# ── Internal async helpers ──────────────────────────────


async def _load_breeding_info(session: "AsyncSession", creature_id: "uuid.UUID") -> CreatureBreedingInfo:

    query = select(CreatureBreedingInfo).where(CreatureBreedingInfo.creature_id == creature_id)
    result = await session.execute(query)
    info = result.scalar_one_or_none()
    if info is None:
        msg = "Breeding info not found for creature"
        raise NotFoundError(msg)
    return info


async def _load_and_validate_breed_pair(
    session: "AsyncSession",
    parent1_id: "uuid.UUID",
    parent2_id: "uuid.UUID",
    character_id: "uuid.UUID",
) -> _BreedPair:
    creature_repo = PlayerCreatureRepository(session)

    creature1 = await creature_repo.get_by_id_and_owner(parent1_id, character_id)
    if creature1 is None:
        msg = "First parent not found"
        raise NotFoundError(msg)

    creature2 = await creature_repo.get_by_id_and_owner(parent2_id, character_id)
    if creature2 is None:
        msg = "Second parent not found"
        raise NotFoundError(msg)

    species_repo = CreatureSpeciesRepository(session)
    species1 = await species_repo.get_by_id_or_raise(creature1.species_id, "First parent species not found")
    species2 = await species_repo.get_by_id_or_raise(creature2.species_id, "Second parent species not found")

    info1 = await _load_breeding_info(session, creature1.id)
    info2 = await _load_breeding_info(session, creature2.id)

    compatible, reason = _can_breed_pair(creature1, creature2, species1, species2, info1, info2)
    if not compatible:
        raise AppValidationError(reason)

    return _BreedPair(
        creature1=creature1,
        creature2=creature2,
        species1=species1,
        species2=species2,
        info1=info1,
        info2=info2,
    )


async def _create_egg_from_parents(
    session: "AsyncSession",
    pair: _BreedPair,
    character_id: "uuid.UUID",
    offspring_species: "CreatureSpecies",
) -> EggReadDTO:
    # Determine mother/father
    if pair.creature1.gender == "female":
        mother_id = pair.creature1.id
        father_id = pair.creature2.id
    else:
        mother_id = pair.creature2.id
        father_id = pair.creature1.id

    egg_dto = EggCreateDTO(
        owner_character_id=character_id,
        mother_id=mother_id,
        father_id=father_id,
        species_id=offspring_species.id,
        required_steps=offspring_species.hatch_steps,
        inherited_moves=[],
    )

    egg_repo = EggRepository(session)
    return await egg_repo.save(egg_dto)


def _finalize_breed(info1: CreatureBreedingInfo, info2: CreatureBreedingInfo) -> None:
    now = datetime.now(UTC)
    info1.breed_count += 1
    info1.last_breed_time = now
    info2.breed_count += 1
    info2.last_breed_time = now


async def _create_hatched_creature(
    session: "AsyncSession",
    species: "CreatureSpecies",
    owner_character_id: "uuid.UUID",
    generation: int,
) -> PlayerCreatureReadDTO:
    ivs = _roll_ivs()
    nature = _pick_random_nature()
    is_shiny = _roll_shiny()
    gender = _determine_gender(species.gender_ratio)

    evs = {
        "ev_hp": 0,
        "ev_attack": 0,
        "ev_defense": 0,
        "ev_special_attack": 0,
        "ev_special_defense": 0,
        "ev_speed": 0,
    }

    stats = calculate_all_stats(species, 1, nature, ivs, evs)

    create_dto = PlayerCreatureCreateDTO(
        owner_character_id=owner_character_id,
        species_id=species.id,
        gender=gender,
        is_shiny=is_shiny,
        happiness=HAPPINESS_HATCHED,
        nature=nature,
        level=1,
        iv_hp=ivs["iv_hp"],
        iv_attack=ivs["iv_attack"],
        iv_defense=ivs["iv_defense"],
        iv_special_attack=ivs["iv_special_attack"],
        iv_special_defense=ivs["iv_special_defense"],
        iv_speed=ivs["iv_speed"],
        current_hp=stats["current_hp"],
        max_hp=stats["max_hp"],
        attack=stats["attack"],
        defense=stats["defense"],
        special_attack=stats["special_attack"],
        special_defense=stats["special_defense"],
        speed=stats["speed"],
    )

    creature_repo = PlayerCreatureRepository(session)
    result = await creature_repo.save(create_dto)

    breeding_info = CreatureBreedingInfo(creature_id=result.id, generation=generation)
    session.add(breeding_info)
    await session.flush()

    return result


async def _auto_add_to_party(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    creature_id: "uuid.UUID",
) -> None:
    party_repo = PartySlotRepository(session)
    count = await party_repo.count_party(character_id)
    if count < MAX_PARTY_SIZE:
        party_dto = PartySlotCreateDTO(
            character_id=character_id,
            creature_id=creature_id,
            slot=count,
        )
        await party_repo.save(party_dto)


# ── Public service functions ────────────────────────────


async def check_compatibility(
    session: "AsyncSession",
    parent1_id: "uuid.UUID",
    parent2_id: "uuid.UUID",
    character_id: "uuid.UUID",
) -> CompatibilityResultDTO:
    creature_repo = PlayerCreatureRepository(session)

    creature1 = await creature_repo.get_by_id_and_owner(parent1_id, character_id)
    if creature1 is None:
        msg = "First parent not found"
        raise NotFoundError(msg)

    creature2 = await creature_repo.get_by_id_and_owner(parent2_id, character_id)
    if creature2 is None:
        msg = "Second parent not found"
        raise NotFoundError(msg)

    species_repo = CreatureSpeciesRepository(session)
    species1 = await species_repo.get_by_id_or_raise(creature1.species_id, "First parent species not found")
    species2 = await species_repo.get_by_id_or_raise(creature2.species_id, "Second parent species not found")

    info1 = await _load_breeding_info(session, creature1.id)
    info2 = await _load_breeding_info(session, creature2.id)

    compatible, reason = _can_breed_pair(creature1, creature2, species1, species2, info1, info2)

    if not compatible:
        return CompatibilityResultDTO(compatible=False, reason=reason)

    offspring_species_id = _determine_offspring_species_id(species1, species2, creature1, creature2)
    offspring_species = await species_repo.get_by_id_or_raise(offspring_species_id, "Offspring species not found")

    return CompatibilityResultDTO(
        compatible=True,
        reason=reason,
        offspring_species_id=offspring_species_id,
        offspring_species_name=offspring_species.name,
        fee_tokecoin=settings.economy.cost.breeding_base,
    )


async def breed_off_chain(
    session: "AsyncSession",
    parent1_id: "uuid.UUID",
    parent2_id: "uuid.UUID",
    character_id: "uuid.UUID",
) -> EggReadDTO:
    pair = await _load_and_validate_breed_pair(session, parent1_id, parent2_id, character_id)

    # Debit tokeCOIN
    await debit(
        session,
        CurrencyOperationDTO(
            character_id=character_id,
            currency_code="TOKECOIN",
            amount=settings.economy.cost.breeding_base,
            reason="BREEDING_OFF_CHAIN",
        ),
    )

    offspring_species_id = _determine_offspring_species_id(pair.species1, pair.species2, pair.creature1, pair.creature2)
    species_repo = CreatureSpeciesRepository(session)
    offspring_species = await species_repo.get_by_id_or_raise(offspring_species_id, "Offspring species not found")

    egg = await _create_egg_from_parents(session, pair, character_id, offspring_species)
    _finalize_breed(pair.info1, pair.info2)
    await session.flush()

    return egg


async def list_eggs(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    limit: int = 20,
    offset: int = 0,
) -> "PaginatedResult[EggReadDTO]":

    egg_repo = EggRepository(session)
    return await egg_repo.get_unhatched_by_owner(character_id, limit, offset)


async def get_egg(
    session: "AsyncSession",
    egg_id: "uuid.UUID",
    character_id: "uuid.UUID",
) -> EggReadDTO:
    egg_repo = EggRepository(session)
    egg = await egg_repo.get_by_id_and_owner(egg_id, character_id)
    if egg is None:
        msg = "Egg not found"
        raise NotFoundError(msg)
    return EggRepository.to_read_dto(egg)


async def add_steps(
    session: "AsyncSession",
    egg_id: "uuid.UUID",
    character_id: "uuid.UUID",
    steps: int,
) -> EggReadDTO:
    egg_repo = EggRepository(session)
    egg = await egg_repo.get_by_id_and_owner(egg_id, character_id)
    if egg is None:
        msg = "Egg not found"
        raise NotFoundError(msg)
    if egg.hatched_at is not None:
        msg = "Egg has already hatched"
        raise AppValidationError(msg)

    egg.current_steps = min(egg.current_steps + steps, egg.required_steps)
    await session.flush()

    return EggRepository.to_read_dto(egg)


async def hatch_egg(
    session: "AsyncSession",
    egg_id: "uuid.UUID",
    character_id: "uuid.UUID",
) -> HatchResultDTO:
    egg_repo = EggRepository(session)
    egg = await egg_repo.get_by_id_and_owner(egg_id, character_id)
    if egg is None:
        msg = "Egg not found"
        raise NotFoundError(msg)
    if egg.hatched_at is not None:
        msg = "Egg has already hatched"
        raise AppValidationError(msg)
    if egg.current_steps < egg.required_steps:
        msg = "Egg is not ready to hatch"
        raise AppValidationError(msg)

    species_repo = CreatureSpeciesRepository(session)
    species = await species_repo.get_by_id_or_raise(egg.species_id, "Egg species not found")

    # Determine generation from parents
    generation = 0
    parent_gens: list[int] = []
    if egg.mother_id is not None:
        mother_info = await _load_breeding_info_safe(session, egg.mother_id)
        if mother_info is not None:
            parent_gens.append(mother_info.generation)
    if egg.father_id is not None:
        father_info = await _load_breeding_info_safe(session, egg.father_id)
        if father_info is not None:
            parent_gens.append(father_info.generation)
    if parent_gens:
        generation = max(parent_gens) + 1

    creature = await _create_hatched_creature(session, species, character_id, generation)
    await _auto_add_to_party(session, character_id, creature.id)

    egg.hatched_at = datetime.now(UTC)
    egg.hatched_creature_id = creature.id
    await session.flush()

    egg_dto = EggRepository.to_read_dto(egg)
    return HatchResultDTO(egg=egg_dto, creature=creature)


async def _load_breeding_info_safe(session: "AsyncSession", creature_id: "uuid.UUID") -> CreatureBreedingInfo | None:

    query = select(CreatureBreedingInfo).where(CreatureBreedingInfo.creature_id == creature_id)
    result = await session.execute(query)
    return result.scalar_one_or_none()


async def create_on_chain_request(
    session: "AsyncSession",
    sire_id: "uuid.UUID",
    dam_id: "uuid.UUID",
    character_id: "uuid.UUID",
) -> BreedingRequestReadDTO:
    pair = await _load_and_validate_breed_pair(session, sire_id, dam_id, character_id)

    fee = _calculate_on_chain_fee(pair.info1.breed_count, pair.info2.breed_count)

    # Mark parents as pending
    pair.info1.pending_breed = True
    pair.info2.pending_breed = True

    request_dto = BreedingRequestCreateDTO(
        character_id=character_id,
        sire_creature_id=sire_id,
        dam_creature_id=dam_id,
        fee_paid=fee,
    )

    req_repo = BreedingRequestRepository(session)
    result = await req_repo.save(request_dto)
    await session.flush()

    return result


async def confirm_on_chain_breed(
    session: "AsyncSession",
    request_id: "uuid.UUID",
    tx_hash: str,
    character_id: "uuid.UUID",
) -> BreedingRequestReadDTO:
    req_repo = BreedingRequestRepository(session)
    request = await req_repo.get_by_id_and_owner(request_id, character_id)
    if request is None:
        msg = "Breeding request not found"
        raise NotFoundError(msg)
    if request.status != BreedingRequestStatus.PENDING:
        msg = f"Request is not pending (status: {request.status})"
        raise AppValidationError(msg)

    request.tx_hash = tx_hash
    request.status = BreedingRequestStatus.EXECUTING

    # Load creatures and species for egg creation
    creature_repo = PlayerCreatureRepository(session)
    creature1 = await creature_repo.get_by_id_or_raise(request.sire_creature_id, "Sire creature not found")
    creature2 = await creature_repo.get_by_id_or_raise(request.dam_creature_id, "Dam creature not found")

    species_repo = CreatureSpeciesRepository(session)
    species1 = await species_repo.get_by_id_or_raise(creature1.species_id, "Sire species not found")
    species2 = await species_repo.get_by_id_or_raise(creature2.species_id, "Dam species not found")

    info1 = await _load_breeding_info(session, creature1.id)
    info2 = await _load_breeding_info(session, creature2.id)

    pair = _BreedPair(
        creature1=creature1,
        creature2=creature2,
        species1=species1,
        species2=species2,
        info1=info1,
        info2=info2,
    )

    offspring_species_id = _determine_offspring_species_id(species1, species2, creature1, creature2)
    offspring_species = await species_repo.get_by_id_or_raise(offspring_species_id, "Offspring species not found")

    await _create_egg_from_parents(session, pair, character_id, offspring_species)
    _finalize_breed(info1, info2)

    # Unset pending
    info1.pending_breed = False
    info2.pending_breed = False

    request.status = BreedingRequestStatus.COMPLETED
    request.completed_at = datetime.now(UTC)
    await session.flush()

    return BreedingRequestReadDTO.model_validate(request)


async def cancel_on_chain_breed(
    session: "AsyncSession",
    request_id: "uuid.UUID",
    character_id: "uuid.UUID",
) -> BreedingRequestReadDTO:
    req_repo = BreedingRequestRepository(session)
    request = await req_repo.get_by_id_and_owner(request_id, character_id)
    if request is None:
        msg = "Breeding request not found"
        raise NotFoundError(msg)
    if request.status != BreedingRequestStatus.PENDING:
        msg = f"Request is not pending (status: {request.status})"
        raise AppValidationError(msg)

    # Unset pending on parents
    if request.sire_creature_id is not None:
        sire_info = await _load_breeding_info_safe(session, request.sire_creature_id)
        if sire_info is not None:
            sire_info.pending_breed = False
    if request.dam_creature_id is not None:
        dam_info = await _load_breeding_info_safe(session, request.dam_creature_id)
        if dam_info is not None:
            dam_info.pending_breed = False

    request.status = BreedingRequestStatus.CANCELLED
    request.completed_at = datetime.now(UTC)
    await session.flush()

    return BreedingRequestReadDTO.model_validate(request)


def get_fee_table() -> BreedingFeeTableDTO:
    base = settings.ton.base_breeding_fee_nanoton
    rows: list[BreedingFeeRowDTO] = []
    for count in range(MAX_BREED_COUNT + 1):
        fee_nanoton = base * (2**count)
        fee_ton = f"{fee_nanoton / 1_000_000_000:.2f}"
        rows.append(BreedingFeeRowDTO(breed_count=count, fee_nanoton=fee_nanoton, fee_ton=fee_ton))
    return BreedingFeeTableDTO(rows=rows)


async def list_requests(
    session: "AsyncSession",
    character_id: "uuid.UUID",
    status_filter: BreedingRequestStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> "PaginatedResult[BreedingRequestReadDTO]":

    req_repo = BreedingRequestRepository(session)
    return await req_repo.get_by_character(character_id, status_filter, limit, offset)
