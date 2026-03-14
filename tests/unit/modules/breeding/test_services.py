import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.breeding.constants import BreedingRequestStatus, EggGroup
from src.modules.breeding.services import (
    _BreedPair,
    _calculate_on_chain_fee,
    _can_breed_pair,
    _check_breeding_info,
    _determine_gender,
    _determine_offspring_species_id,
    _get_cooldown_seconds,
    _load_breeding_info_safe,
    add_steps,
    breed_off_chain,
    cancel_on_chain_breed,
    check_compatibility,
    confirm_on_chain_breed,
    create_on_chain_request,
    get_fee_table,
    hatch_egg,
    list_requests,
)
from src.modules.player_creatures.constants import MAX_BREED_COUNT

_PATCH_CREATURE_REPO = "src.modules.breeding.services.PlayerCreatureRepository"
_PATCH_SPECIES_REPO = "src.modules.breeding.services.CreatureSpeciesRepository"
_PATCH_EGG_REPO = "src.modules.breeding.services.EggRepository"
_PATCH_PARTY_REPO = "src.modules.breeding.services.PartySlotRepository"
_PATCH_DEBIT = "src.modules.breeding.services.debit"
_PATCH_CALC_STATS = "src.modules.breeding.services.calculate_all_stats"
_PATCH_ROLL_IVS = "src.modules.breeding.services._roll_ivs"
_PATCH_ROLL_SHINY = "src.modules.breeding.services._roll_shiny"
_PATCH_PICK_NATURE = "src.modules.breeding.services._pick_random_nature"
_PATCH_LOAD_BREED_INFO = "src.modules.breeding.services._load_breeding_info"
_PATCH_LOAD_BREED_INFO_SAFE = "src.modules.breeding.services._load_breeding_info_safe"
_PATCH_TO_READ_DTO = "src.modules.breeding.services.EggRepository.to_read_dto"
_PATCH_BREED_REQ_REPO = "src.modules.breeding.services.BreedingRequestRepository"
_PATCH_LOAD_VALIDATE = "src.modules.breeding.services._load_and_validate_breed_pair"
_PATCH_CALC_FEE = "src.modules.breeding.services._calculate_on_chain_fee"


def _make_creature(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "owner_character_id": uuid.uuid4(),
        "species_id": uuid.uuid4(),
        "gender": "male",
        "level": 10,
        "happiness": 70,
        "nature": "hardy",
        "is_shiny": False,
        "nickname": None,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_species(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "name": "Bulbasaur",
        "slug": "bulbasaur",
        "egg_groups": ["monster", "grass"],
        "gender_ratio": 4,
        "hatch_steps": 5000,
        "base_hp": 45,
        "base_attack": 49,
        "base_defense": 49,
        "base_special_attack": 65,
        "base_special_defense": 65,
        "base_speed": 45,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_breeding_info(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "creature_id": uuid.uuid4(),
        "generation": 0,
        "breed_count": 0,
        "last_breed_time": None,
        "pending_breed": False,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_egg(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "owner_character_id": uuid.uuid4(),
        "mother_id": uuid.uuid4(),
        "father_id": uuid.uuid4(),
        "species_id": uuid.uuid4(),
        "current_steps": 0,
        "required_steps": 5000,
        "inherited_moves": [],
        "created_at": datetime.now(UTC),
        "hatched_at": None,
        "hatched_creature_id": None,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_breeding_request(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "character_id": uuid.uuid4(),
        "sire_creature_id": uuid.uuid4(),
        "dam_creature_id": uuid.uuid4(),
        "breed_id": None,
        "tx_hash": None,
        "status": BreedingRequestStatus.PENDING,
        "fee_paid": 500_000_000,
        "child_creature_id": None,
        "error_message": None,
        "created_at": datetime.now(UTC),
        "completed_at": None,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# ── Pure helper tests ───────────────────────────────────


class TestGetCooldownSeconds:
    def test_gen_0(self) -> None:
        assert _get_cooldown_seconds(0) == 300

    def test_gen_3(self) -> None:
        assert _get_cooldown_seconds(3) == 3600

    def test_gen_5_default(self) -> None:
        assert _get_cooldown_seconds(5) == 86400

    def test_gen_10_default(self) -> None:
        assert _get_cooldown_seconds(10) == 86400


class TestCanBreedPair:
    def test_same_creature(self) -> None:
        c = _make_creature()
        s = _make_species()
        info = _make_breeding_info()
        ok, reason = _can_breed_pair(c, c, s, s, info, info)
        assert ok is False
        assert "itself" in reason

    def test_undiscovered_egg_group(self) -> None:
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        s1 = _make_species(egg_groups=[EggGroup.UNDISCOVERED])
        s2 = _make_species(egg_groups=["monster"])
        info1, info2 = _make_breeding_info(), _make_breeding_info()
        ok, reason = _can_breed_pair(c1, c2, s1, s2, info1, info2)
        assert ok is False
        assert "undiscovered" in reason.lower()

    def test_two_ditto(self) -> None:
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        s1 = _make_species(egg_groups=[EggGroup.DITTO])
        s2 = _make_species(egg_groups=[EggGroup.DITTO])
        info1, info2 = _make_breeding_info(), _make_breeding_info()
        ok, reason = _can_breed_pair(c1, c2, s1, s2, info1, info2)
        assert ok is False
        assert "Ditto" in reason

    def test_same_gender_non_ditto(self) -> None:
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="male")
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        info1, info2 = _make_breeding_info(), _make_breeding_info()
        ok, reason = _can_breed_pair(c1, c2, s1, s2, info1, info2)
        assert ok is False
        assert "opposite genders" in reason

    def test_no_shared_egg_group(self) -> None:
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        s1 = _make_species(egg_groups=["bug"])
        s2 = _make_species(egg_groups=["dragon"])
        info1, info2 = _make_breeding_info(), _make_breeding_info()
        ok, reason = _can_breed_pair(c1, c2, s1, s2, info1, info2)
        assert ok is False
        assert "no egg group" in reason.lower()

    def test_breed_count_exceeded(self) -> None:
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        info1 = _make_breeding_info(breed_count=MAX_BREED_COUNT)
        info2 = _make_breeding_info()
        ok, reason = _can_breed_pair(c1, c2, s1, s2, info1, info2)
        assert ok is False
        assert "breed limit" in reason.lower()

    def test_pending_breed(self) -> None:
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        info1 = _make_breeding_info(pending_breed=True)
        info2 = _make_breeding_info()
        ok, reason = _can_breed_pair(c1, c2, s1, s2, info1, info2)
        assert ok is False
        assert "pending" in reason.lower()

    def test_cooldown_active(self) -> None:
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        info1 = _make_breeding_info(last_breed_time=datetime.now(UTC) - timedelta(seconds=10))
        info2 = _make_breeding_info()
        ok, reason = _can_breed_pair(c1, c2, s1, s2, info1, info2)
        assert ok is False
        assert "cooldown" in reason.lower()

    def test_valid_pair(self) -> None:
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        s1 = _make_species(egg_groups=["monster", "grass"])
        s2 = _make_species(egg_groups=["monster"])
        info1 = _make_breeding_info()
        info2 = _make_breeding_info()
        ok, reason = _can_breed_pair(c1, c2, s1, s2, info1, info2)
        assert ok is True
        assert reason == "Compatible"

    def test_ditto_bypasses_gender_and_egg_group(self) -> None:
        c1 = _make_creature(gender=None)  # genderless
        c2 = _make_creature(gender="male")
        s1 = _make_species(egg_groups=[EggGroup.DITTO])
        s2 = _make_species(egg_groups=["dragon"])
        info1 = _make_breeding_info()
        info2 = _make_breeding_info()
        ok, _reason = _can_breed_pair(c1, c2, s1, s2, info1, info2)
        assert ok is True


class TestDetermineOffspringSpeciesId:
    def test_one_ditto_returns_non_ditto(self) -> None:
        s_ditto = _make_species(egg_groups=[EggGroup.DITTO])
        s_other = _make_species(egg_groups=["monster"])
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        result = _determine_offspring_species_id(s_ditto, s_other, c1, c2)
        assert result == s_other.id

    def test_ditto_second_returns_species1(self) -> None:
        """Line 162: when species2 is Ditto and species1 is not, return species1.id."""
        s_normal = _make_species(egg_groups=["monster"])
        s_ditto = _make_species(egg_groups=[EggGroup.DITTO])
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        result = _determine_offspring_species_id(s_normal, s_ditto, c1, c2)
        assert result == s_normal.id

    def test_both_non_ditto_returns_female_species(self) -> None:
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        result = _determine_offspring_species_id(s1, s2, c1, c2)
        # creature1 is male, so female is creature2 → species2
        assert result == s2.id

    def test_female_first_returns_species1(self) -> None:
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        c1 = _make_creature(gender="female")
        c2 = _make_creature(gender="male")
        result = _determine_offspring_species_id(s1, s2, c1, c2)
        assert result == s1.id

    def test_male_first_returns_species2(self) -> None:
        """Line 167: both non-ditto, creature1 is male -> offspring is species2."""
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        result = _determine_offspring_species_id(s1, s2, c1, c2)
        assert result == s2.id


class TestCalculateOnChainFee:
    def test_breed_count_zero(self) -> None:
        fee = _calculate_on_chain_fee(0, 0)
        assert fee == 500_000_000  # base

    def test_breed_count_three(self) -> None:
        fee = _calculate_on_chain_fee(3, 0)
        assert fee == 500_000_000 * 8  # base * 2^3

    def test_uses_max_count(self) -> None:
        fee = _calculate_on_chain_fee(1, 3)
        assert fee == 500_000_000 * 8


class TestDetermineGender:
    def test_none_genderless(self) -> None:
        assert _determine_gender(None) is None

    def test_zero_always_male(self) -> None:
        assert _determine_gender(0) == "male"

    def test_eight_always_female(self) -> None:
        assert _determine_gender(8) == "female"

    def test_ratio_returns_valid_gender(self) -> None:
        gender = _determine_gender(4)
        assert gender in ("male", "female")


# ── Async service tests ─────────────────────────────────


class TestCheckCompatibility:
    async def test_compatible_pair(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        c1 = _make_creature(gender="male", owner_character_id=char_id)
        c2 = _make_creature(gender="female", owner_character_id=char_id)
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.side_effect = [c1, c2]

        s1 = _make_species(id=c1.species_id, egg_groups=["monster"])
        s2 = _make_species(id=c2.species_id, egg_groups=["monster"])
        offspring_species = _make_species(name="Offspring")
        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.side_effect = [s1, s2, offspring_species]

        info1 = _make_breeding_info()
        info2 = _make_breeding_info()

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
            patch(_PATCH_LOAD_BREED_INFO, side_effect=[info1, info2]),
        ):
            result = await check_compatibility(session, c1.id, c2.id, char_id)

        assert result.compatible is True
        assert result.offspring_species_name == "Offspring"

    async def test_first_parent_not_found(self) -> None:
        session = AsyncMock()
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            pytest.raises(NotFoundError, match="First parent not found"),
        ):
            await check_compatibility(session, uuid.uuid4(), uuid.uuid4(), uuid.uuid4())

    async def test_second_parent_not_found(self) -> None:
        """Lines 374-375: second parent not found raises NotFoundError."""
        session = AsyncMock()
        char_id = uuid.uuid4()
        c1 = _make_creature(owner_character_id=char_id)

        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.side_effect = [c1, None]

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            pytest.raises(NotFoundError, match="Second parent not found"),
        ):
            await check_compatibility(session, c1.id, uuid.uuid4(), char_id)

    async def test_incompatible(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        c1 = _make_creature(gender="male", owner_character_id=char_id)
        c2 = _make_creature(gender="male", owner_character_id=char_id)
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.side_effect = [c1, c2]

        s1 = _make_species(id=c1.species_id, egg_groups=["monster"])
        s2 = _make_species(id=c2.species_id, egg_groups=["monster"])
        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.side_effect = [s1, s2]

        info1 = _make_breeding_info()
        info2 = _make_breeding_info()

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
            patch(_PATCH_LOAD_BREED_INFO, side_effect=[info1, info2]),
        ):
            result = await check_compatibility(session, c1.id, c2.id, char_id)

        assert result.compatible is False
        assert "opposite genders" in result.reason


class TestBreedOffChain:
    async def test_success_debits_currency(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        c1 = _make_creature(gender="male", owner_character_id=char_id)
        c2 = _make_creature(gender="female", owner_character_id=char_id)
        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.side_effect = [c1, c2]

        s1 = _make_species(id=c1.species_id, egg_groups=["monster"])
        s2 = _make_species(id=c2.species_id, egg_groups=["monster"])
        offspring_species = _make_species(hatch_steps=5000)
        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.side_effect = [s1, s2, offspring_species]

        info1 = _make_breeding_info()
        info2 = _make_breeding_info()

        egg_read_dto = MagicMock()
        egg_repo = AsyncMock()
        egg_repo.save.return_value = egg_read_dto

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
            patch(_PATCH_LOAD_BREED_INFO, side_effect=[info1, info2]),
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            patch(_PATCH_DEBIT) as mock_debit,
        ):
            result = await breed_off_chain(session, c1.id, c2.id, char_id)

        mock_debit.assert_awaited_once()
        assert result is egg_read_dto
        assert info1.breed_count == 1
        assert info2.breed_count == 1


class TestAddSteps:
    async def test_adds_steps(self) -> None:
        session = AsyncMock()
        egg = _make_egg(current_steps=100, required_steps=5000)
        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = egg
        mock_dto = MagicMock()

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            patch(_PATCH_TO_READ_DTO, return_value=mock_dto),
        ):
            await add_steps(session, egg.id, egg.owner_character_id, 200)

        assert egg.current_steps == 300

    async def test_caps_at_required(self) -> None:
        session = AsyncMock()
        egg = _make_egg(current_steps=4900, required_steps=5000)
        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = egg
        mock_dto = MagicMock()

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            patch(_PATCH_TO_READ_DTO, return_value=mock_dto),
        ):
            await add_steps(session, egg.id, egg.owner_character_id, 500)

        assert egg.current_steps == 5000

    async def test_rejects_hatched_egg(self) -> None:
        session = AsyncMock()
        egg = _make_egg(hatched_at=datetime.now(UTC))
        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = egg

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            pytest.raises(AppValidationError, match="already hatched"),
        ):
            await add_steps(session, egg.id, egg.owner_character_id, 100)


class TestHatchEgg:
    async def test_creates_creature_and_adds_to_party(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        egg = _make_egg(
            owner_character_id=char_id,
            current_steps=5000,
            required_steps=5000,
        )
        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = egg

        species = _make_species(id=egg.species_id)
        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.return_value = species

        mother_info = _make_breeding_info(generation=1)
        father_info = _make_breeding_info(generation=2)

        new_ivs = {
            "iv_hp": 15,
            "iv_attack": 15,
            "iv_defense": 15,
            "iv_special_attack": 15,
            "iv_special_defense": 15,
            "iv_speed": 15,
        }
        new_stats = {
            "max_hp": 20,
            "current_hp": 20,
            "attack": 10,
            "defense": 10,
            "special_attack": 12,
            "special_defense": 12,
            "speed": 10,
        }

        creature_result = MagicMock()
        creature_result.id = uuid.uuid4()
        creature_repo = AsyncMock()
        creature_repo.save.return_value = creature_result

        party_repo = AsyncMock()
        party_repo.count_party.return_value = 2

        mock_egg_dto = MagicMock()
        mock_hatch_result = MagicMock()

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
            patch(_PATCH_LOAD_BREED_INFO_SAFE, side_effect=[mother_info, father_info]),
            patch(_PATCH_ROLL_IVS, return_value=new_ivs),
            patch(_PATCH_ROLL_SHINY, return_value=False),
            patch(_PATCH_PICK_NATURE, return_value="hardy"),
            patch(_PATCH_CALC_STATS, return_value=new_stats),
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_PARTY_REPO, return_value=party_repo),
            patch(_PATCH_TO_READ_DTO, return_value=mock_egg_dto),
            patch("src.modules.breeding.services.HatchResultDTO", return_value=mock_hatch_result),
        ):
            result = await hatch_egg(session, egg.id, char_id)

        assert result is mock_hatch_result
        assert egg.hatched_at is not None
        assert egg.hatched_creature_id == creature_result.id
        party_repo.save.assert_awaited_once()

    async def test_rejects_not_ready(self) -> None:
        session = AsyncMock()
        egg = _make_egg(current_steps=100, required_steps=5000)
        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = egg

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            pytest.raises(AppValidationError, match="not ready"),
        ):
            await hatch_egg(session, egg.id, egg.owner_character_id)

    async def test_rejects_already_hatched(self) -> None:
        session = AsyncMock()
        egg = _make_egg(hatched_at=datetime.now(UTC), current_steps=5000, required_steps=5000)
        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = egg

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            pytest.raises(AppValidationError, match="already hatched"),
        ):
            await hatch_egg(session, egg.id, egg.owner_character_id)


# ── Edge-case tests for _check_breeding_info ───────────


class TestCheckBreedingInfoEdges:
    def test_second_parent_breed_limit(self) -> None:
        info1 = _make_breeding_info(breed_count=0)
        info2 = _make_breeding_info(breed_count=MAX_BREED_COUNT)
        ok, reason = _check_breeding_info(info1, info2)
        assert ok is False
        assert "Second parent has reached the breed limit" in reason

    def test_second_parent_pending(self) -> None:
        info1 = _make_breeding_info(pending_breed=False)
        info2 = _make_breeding_info(pending_breed=True)
        ok, reason = _check_breeding_info(info1, info2)
        assert ok is False
        assert "Second parent has a pending breed request" in reason

    def test_second_parent_cooldown(self) -> None:
        info1 = _make_breeding_info()
        info2 = _make_breeding_info(last_breed_time=datetime.now(UTC) - timedelta(seconds=10))
        ok, reason = _check_breeding_info(info1, info2)
        assert ok is False
        assert "cooldown" in reason.lower()


# ── _load_breeding_info_safe tests ─────────────────────


class TestLoadBreedingInfoSafe:
    async def test_returns_none_when_not_found(self) -> None:
        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute.return_value = mock_result

        result = await _load_breeding_info_safe(session, uuid.uuid4())
        assert result is None

    async def test_returns_info(self) -> None:
        session = AsyncMock()
        info = _make_breeding_info()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = info
        session.execute.return_value = mock_result

        result = await _load_breeding_info_safe(session, uuid.uuid4())
        assert result is info


# ── create_on_chain_request tests ──────────────────────


class TestCreateOnChainRequest:
    async def test_success_marks_pending(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        sire_id = uuid.uuid4()
        dam_id = uuid.uuid4()

        info1 = _make_breeding_info(breed_count=1)
        info2 = _make_breeding_info(breed_count=2)
        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        pair = _BreedPair(creature1=c1, creature2=c2, species1=s1, species2=s2, info1=info1, info2=info2)

        req_repo = AsyncMock()
        mock_result = MagicMock()
        req_repo.save.return_value = mock_result

        with (
            patch(_PATCH_LOAD_VALIDATE, return_value=pair),
            patch(_PATCH_CALC_FEE, return_value=500_000_000),
            patch(_PATCH_BREED_REQ_REPO, return_value=req_repo),
        ):
            result = await create_on_chain_request(session, sire_id, dam_id, char_id)

        assert info1.pending_breed is True
        assert info2.pending_breed is True
        assert result is mock_result
        req_repo.save.assert_awaited_once()

    async def test_validation_fails_raises(self) -> None:
        session = AsyncMock()

        with (
            patch(_PATCH_LOAD_VALIDATE, side_effect=AppValidationError("incompatible")),
            pytest.raises(AppValidationError, match="incompatible"),
        ):
            await create_on_chain_request(session, uuid.uuid4(), uuid.uuid4(), uuid.uuid4())


# ── confirm_on_chain_breed tests ───────────────────────


class TestConfirmOnChainBreed:
    async def test_success_creates_egg(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        request_id = uuid.uuid4()
        tx_hash = "0xabc123"

        sire_id = uuid.uuid4()
        dam_id = uuid.uuid4()

        request = _make_breeding_request(
            id=request_id,
            character_id=char_id,
            sire_creature_id=sire_id,
            dam_creature_id=dam_id,
            status=BreedingRequestStatus.PENDING,
        )

        req_repo = AsyncMock()
        req_repo.get_by_id_and_owner.return_value = request

        c1 = _make_creature(id=sire_id, gender="male", species_id=uuid.uuid4())
        c2 = _make_creature(id=dam_id, gender="female", species_id=uuid.uuid4())
        creature_repo = AsyncMock()
        creature_repo.get_by_id_or_raise.side_effect = [c1, c2]

        s1 = _make_species(id=c1.species_id, egg_groups=["monster"])
        s2 = _make_species(id=c2.species_id, egg_groups=["monster"])
        offspring_species = _make_species(hatch_steps=5000)
        species_repo = AsyncMock()
        species_repo.get_by_id_or_raise.side_effect = [s1, s2, offspring_species]

        info1 = _make_breeding_info(breed_count=0)
        info2 = _make_breeding_info(breed_count=0)

        egg_repo = AsyncMock()
        egg_read_dto = MagicMock()
        egg_repo.save.return_value = egg_read_dto

        mock_read_dto = MagicMock()

        with (
            patch(_PATCH_BREED_REQ_REPO, return_value=req_repo),
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            patch(_PATCH_SPECIES_REPO, return_value=species_repo),
            patch(_PATCH_LOAD_BREED_INFO, side_effect=[info1, info2]),
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            patch(
                "src.modules.breeding.services.BreedingRequestReadDTO.model_validate",
                return_value=mock_read_dto,
            ),
        ):
            result = await confirm_on_chain_breed(session, request_id, tx_hash, char_id)

        assert request.status == BreedingRequestStatus.COMPLETED
        assert info1.pending_breed is False
        assert info2.pending_breed is False
        assert request.tx_hash == tx_hash
        assert result is mock_read_dto

    async def test_not_found_raises(self) -> None:
        session = AsyncMock()
        req_repo = AsyncMock()
        req_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_BREED_REQ_REPO, return_value=req_repo),
            pytest.raises(NotFoundError, match="Breeding request not found"),
        ):
            await confirm_on_chain_breed(session, uuid.uuid4(), "0xabc", uuid.uuid4())

    async def test_not_pending_raises(self) -> None:
        session = AsyncMock()
        request = _make_breeding_request(status=BreedingRequestStatus.COMPLETED)
        req_repo = AsyncMock()
        req_repo.get_by_id_and_owner.return_value = request

        with (
            patch(_PATCH_BREED_REQ_REPO, return_value=req_repo),
            pytest.raises(AppValidationError, match="not pending"),
        ):
            await confirm_on_chain_breed(session, request.id, "0xabc", request.character_id)


# ── cancel_on_chain_breed tests ────────────────────────


class TestCancelOnChainBreed:
    async def test_success_unsets_pending(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        sire_id = uuid.uuid4()
        dam_id = uuid.uuid4()

        request = _make_breeding_request(
            character_id=char_id,
            sire_creature_id=sire_id,
            dam_creature_id=dam_id,
            status=BreedingRequestStatus.PENDING,
        )

        req_repo = AsyncMock()
        req_repo.get_by_id_and_owner.return_value = request

        sire_info = _make_breeding_info(pending_breed=True)
        dam_info = _make_breeding_info(pending_breed=True)

        mock_read_dto = MagicMock()

        with (
            patch(_PATCH_BREED_REQ_REPO, return_value=req_repo),
            patch(_PATCH_LOAD_BREED_INFO_SAFE, side_effect=[sire_info, dam_info]),
            patch(
                "src.modules.breeding.services.BreedingRequestReadDTO.model_validate",
                return_value=mock_read_dto,
            ),
        ):
            result = await cancel_on_chain_breed(session, request.id, char_id)

        assert sire_info.pending_breed is False
        assert dam_info.pending_breed is False
        assert request.status == BreedingRequestStatus.CANCELLED
        assert request.completed_at is not None
        assert result is mock_read_dto

    async def test_not_found_raises(self) -> None:
        session = AsyncMock()
        req_repo = AsyncMock()
        req_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_BREED_REQ_REPO, return_value=req_repo),
            pytest.raises(NotFoundError, match="Breeding request not found"),
        ):
            await cancel_on_chain_breed(session, uuid.uuid4(), uuid.uuid4())

    async def test_not_pending_raises(self) -> None:
        session = AsyncMock()
        request = _make_breeding_request(status=BreedingRequestStatus.COMPLETED)
        req_repo = AsyncMock()
        req_repo.get_by_id_and_owner.return_value = request

        with (
            patch(_PATCH_BREED_REQ_REPO, return_value=req_repo),
            pytest.raises(AppValidationError, match="not pending"),
        ):
            await cancel_on_chain_breed(session, request.id, request.character_id)


# ── get_fee_table tests ────────────────────────────────


class TestGetFeeTable:
    def test_returns_fee_rows(self) -> None:
        table = get_fee_table()
        assert len(table.rows) == MAX_BREED_COUNT + 1
        # First row (breed_count=0) should be the base fee
        assert table.rows[0].breed_count == 0
        assert table.rows[0].fee_nanoton == 500_000_000

    def test_fee_doubles_each_row(self) -> None:
        table = get_fee_table()
        for i in range(1, len(table.rows)):
            assert table.rows[i].fee_nanoton == table.rows[i - 1].fee_nanoton * 2


# ── list_requests tests ───────────────────────────────


class TestListRequests:
    async def test_delegates_to_repo(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        mock_paginated = MagicMock()
        req_repo = AsyncMock()
        req_repo.get_by_character.return_value = mock_paginated

        with patch(_PATCH_BREED_REQ_REPO, return_value=req_repo):
            result = await list_requests(session, char_id)

        req_repo.get_by_character.assert_awaited_once_with(char_id, None, 20, 0)
        assert result is mock_paginated

    async def test_delegates_with_status_filter(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()

        mock_paginated = MagicMock()
        req_repo = AsyncMock()
        req_repo.get_by_character.return_value = mock_paginated

        with patch(_PATCH_BREED_REQ_REPO, return_value=req_repo):
            result = await list_requests(
                session, char_id, status_filter=BreedingRequestStatus.PENDING, limit=10, offset=5
            )

        req_repo.get_by_character.assert_awaited_once_with(char_id, BreedingRequestStatus.PENDING, 10, 5)
        assert result is mock_paginated


# ── _load_breeding_info (lines 202-208) ──


class TestLoadBreedingInfo:
    async def test_returns_info_when_found(self) -> None:
        """Lines 202-204: returns breeding info from DB."""
        from src.modules.breeding.services import _load_breeding_info

        session = AsyncMock()
        info = _make_breeding_info()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = info
        session.execute = AsyncMock(return_value=mock_result)

        result = await _load_breeding_info(session, uuid.uuid4())
        assert result is info

    async def test_raises_when_not_found(self) -> None:
        """Lines 205-208: raises NotFoundError when not found."""
        from src.modules.breeding.services import _load_breeding_info

        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        with pytest.raises(NotFoundError, match="Breeding info not found"):
            await _load_breeding_info(session, uuid.uuid4())


# ── _load_and_validate_breed_pair edge cases (lines 221-227) ──


class TestLoadAndValidateBreedPairEdges:
    async def test_first_parent_not_found(self) -> None:
        """Lines 221-222: first parent not found raises NotFoundError."""
        from src.modules.breeding.services import _load_and_validate_breed_pair

        session = AsyncMock()
        char_id = uuid.uuid4()

        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            pytest.raises(NotFoundError, match="First parent not found"),
        ):
            await _load_and_validate_breed_pair(session, uuid.uuid4(), uuid.uuid4(), char_id)

    async def test_second_parent_not_found(self) -> None:
        """Lines 225-227: second parent not found raises NotFoundError."""
        from src.modules.breeding.services import _load_and_validate_breed_pair

        session = AsyncMock()
        char_id = uuid.uuid4()
        c1 = _make_creature(owner_character_id=char_id)

        creature_repo = AsyncMock()
        creature_repo.get_by_id_and_owner.side_effect = [c1, None]

        with (
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            pytest.raises(NotFoundError, match="Second parent not found"),
        ):
            await _load_and_validate_breed_pair(session, c1.id, uuid.uuid4(), char_id)


# ── _create_egg_from_parents (lines 258-259) ──


class TestCreateEggFromParents:
    async def test_male_first_swaps_mother_father(self) -> None:
        """Lines 257-262: when creature1 is male, mother=creature2, father=creature1."""
        from src.modules.breeding.services import _create_egg_from_parents

        session = AsyncMock()
        char_id = uuid.uuid4()

        c1 = _make_creature(gender="male")
        c2 = _make_creature(gender="female")
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        info1 = _make_breeding_info()
        info2 = _make_breeding_info()
        pair = _BreedPair(creature1=c1, creature2=c2, species1=s1, species2=s2, info1=info1, info2=info2)

        offspring_species = _make_species(hatch_steps=5000)

        egg_repo = AsyncMock()
        egg_read_dto = MagicMock()
        egg_repo.save.return_value = egg_read_dto

        with patch(_PATCH_EGG_REPO, return_value=egg_repo):
            result = await _create_egg_from_parents(session, pair, char_id, offspring_species)

        assert result is egg_read_dto
        # Verify the save DTO has correct mother/father
        saved_dto = egg_repo.save.call_args[0][0]
        assert saved_dto.mother_id == c2.id
        assert saved_dto.father_id == c1.id

    async def test_female_first_assigns_mother_father(self) -> None:
        """Lines 257-259: when creature1 is female, mother=creature1, father=creature2."""
        from src.modules.breeding.services import _create_egg_from_parents

        session = AsyncMock()
        char_id = uuid.uuid4()

        c1 = _make_creature(gender="female")
        c2 = _make_creature(gender="male")
        s1 = _make_species(egg_groups=["monster"])
        s2 = _make_species(egg_groups=["monster"])
        info1 = _make_breeding_info()
        info2 = _make_breeding_info()
        pair = _BreedPair(creature1=c1, creature2=c2, species1=s1, species2=s2, info1=info1, info2=info2)

        offspring_species = _make_species(hatch_steps=5000)

        egg_repo = AsyncMock()
        egg_read_dto = MagicMock()
        egg_repo.save.return_value = egg_read_dto

        with patch(_PATCH_EGG_REPO, return_value=egg_repo):
            await _create_egg_from_parents(session, pair, char_id, offspring_species)

        saved_dto = egg_repo.save.call_args[0][0]
        assert saved_dto.mother_id == c1.id
        assert saved_dto.father_id == c2.id


# ── list_eggs (lines 438-439) ──


class TestListEggs:
    async def test_delegates_to_repo(self) -> None:
        """Lines 438-439: delegates to egg repo."""
        from src.modules.breeding.services import list_eggs

        session = AsyncMock()
        char_id = uuid.uuid4()
        mock_paginated = MagicMock()

        egg_repo = AsyncMock()
        egg_repo.get_unhatched_by_owner.return_value = mock_paginated

        with patch(_PATCH_EGG_REPO, return_value=egg_repo):
            result = await list_eggs(session, char_id, limit=10, offset=5)

        egg_repo.get_unhatched_by_owner.assert_awaited_once_with(char_id, 10, 5)
        assert result is mock_paginated


# ── get_egg (lines 447-452) ──


class TestGetEgg:
    async def test_returns_egg(self) -> None:
        """Lines 447-452: returns egg read DTO."""
        from src.modules.breeding.services import get_egg

        session = AsyncMock()
        char_id = uuid.uuid4()
        egg_id = uuid.uuid4()
        egg = _make_egg(id=egg_id, owner_character_id=char_id)

        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = egg

        mock_dto = MagicMock()

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            patch(_PATCH_TO_READ_DTO, return_value=mock_dto),
        ):
            result = await get_egg(session, egg_id, char_id)

        assert result is mock_dto

    async def test_not_found_raises(self) -> None:
        """Lines 449-451: egg not found raises NotFoundError."""
        from src.modules.breeding.services import get_egg

        session = AsyncMock()
        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            pytest.raises(NotFoundError, match="Egg not found"),
        ):
            await get_egg(session, uuid.uuid4(), uuid.uuid4())


# ── add_steps not found (lines 464-465) ──


class TestAddStepsNotFound:
    async def test_not_found_raises(self) -> None:
        """Lines 463-465: egg not found raises NotFoundError."""
        session = AsyncMock()
        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            pytest.raises(NotFoundError, match="Egg not found"),
        ):
            await add_steps(session, uuid.uuid4(), uuid.uuid4(), 100)


# ── hatch_egg not found ──


class TestHatchEggNotFound:
    async def test_egg_not_found_raises(self) -> None:
        session = AsyncMock()
        egg_repo = AsyncMock()
        egg_repo.get_by_id_and_owner.return_value = None

        with (
            patch(_PATCH_EGG_REPO, return_value=egg_repo),
            pytest.raises(NotFoundError, match="Egg not found"),
        ):
            await hatch_egg(session, uuid.uuid4(), uuid.uuid4())


# ── _check_egg_group_compatibility genderless non-ditto ──


class TestEggGroupCompatibilityGenderless:
    def test_genderless_without_ditto_fails(self) -> None:
        """BR-BRD-005: genderless creature without ditto cannot breed."""
        from src.modules.breeding.services import _check_egg_group_compatibility

        c1 = _make_creature(gender="genderless")
        c2 = _make_creature(gender="male")
        s1 = _make_species(egg_groups=["mineral"])
        s2 = _make_species(egg_groups=["mineral"])
        ok, reason = _check_egg_group_compatibility(s1, s2, c1, c2)
        assert ok is False
        assert "Genderless" in reason
