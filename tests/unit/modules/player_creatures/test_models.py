import uuid
from datetime import UTC, datetime

from src.modules.player_creatures.constants import (
    HAPPINESS_DEFAULT,
    MAX_EV_PER_STAT,
    MAX_EV_TOTAL,
    MAX_IV_VALUE,
    MAX_PARTY_SIZE,
)
from src.modules.player_creatures.dto import (
    PlayerCreatureCreateDTO,
    PlayerCreatureGrantDTO,
    PlayerCreatureReadDTO,
)
from src.modules.player_creatures.models import (
    CreatureBreedingInfo,
    CreatureNFT,
    PartySlot,
    PlayerCreature,
    StarterSpecies,
)


class TestPlayerCreatureModel:
    def test_tablename(self) -> None:
        assert PlayerCreature.__tablename__ == "player_creatures"

    def test_instantiation_with_all_fields(self) -> None:
        owner_id = uuid.uuid4()
        species_id = uuid.uuid4()
        item_id = uuid.uuid4()
        ability_id = uuid.uuid4()
        creature = PlayerCreature(
            owner_character_id=owner_id,
            species_id=species_id,
            nickname="Sparky",
            gender="male",
            is_shiny=True,
            happiness=200,
            nature="adamant",
            level=50,
            experience=125000,
            held_item_id=item_id,
            ability_id=ability_id,
            iv_hp=31,
            iv_attack=31,
            iv_defense=20,
            iv_special_attack=15,
            iv_special_defense=25,
            iv_speed=31,
            ev_hp=252,
            ev_attack=252,
            ev_defense=0,
            ev_special_attack=0,
            ev_special_defense=4,
            ev_speed=0,
            current_hp=150,
            max_hp=160,
            attack=200,
            defense=100,
            special_attack=80,
            special_defense=90,
            speed=180,
        )
        assert creature.owner_character_id == owner_id
        assert creature.species_id == species_id
        assert creature.nickname == "Sparky"
        assert creature.gender == "male"
        assert creature.is_shiny is True
        assert creature.happiness == 200
        assert creature.nature == "adamant"
        assert creature.level == 50
        assert creature.experience == 125000
        assert creature.held_item_id == item_id
        assert creature.ability_id == ability_id
        assert creature.iv_hp == 31
        assert creature.iv_attack == 31
        assert creature.ev_hp == 252
        assert creature.ev_attack == 252
        assert creature.current_hp == 150
        assert creature.max_hp == 160
        assert creature.attack == 200
        assert creature.speed == 180


class TestCreatureNFTModel:
    def test_tablename(self) -> None:
        assert CreatureNFT.__tablename__ == "creature_nfts"

    def test_instantiation(self) -> None:
        creature_id = uuid.uuid4()
        now = datetime.now(tz=UTC)
        nft = CreatureNFT(
            creature_id=creature_id,
            nft_address="EQC...abc123",
            nft_minted_at=now,
            catch_tx_hash="0xdeadbeef",
            caught_on_chain_at=now,
            catch_battle_id=uuid.uuid4(),
        )
        assert nft.creature_id == creature_id
        assert nft.nft_address == "EQC...abc123"
        assert nft.nft_minted_at == now
        assert nft.catch_tx_hash == "0xdeadbeef"


class TestCreatureBreedingInfoModel:
    def test_defaults(self) -> None:
        col_gen = CreatureBreedingInfo.__table__.c.generation
        col_breed = CreatureBreedingInfo.__table__.c.breed_count
        col_pending = CreatureBreedingInfo.__table__.c.pending_breed
        assert col_gen.default is not None
        assert col_gen.default.arg == 0
        assert col_breed.default is not None
        assert col_breed.default.arg == 0
        assert col_pending.default is not None
        assert col_pending.default.arg is False

    def test_instantiation(self) -> None:
        creature_id = uuid.uuid4()
        breeding = CreatureBreedingInfo(
            creature_id=creature_id,
            generation=2,
            breed_count=3,
            pending_breed=True,
        )
        assert breeding.creature_id == creature_id
        assert breeding.generation == 2
        assert breeding.breed_count == 3
        assert breeding.pending_breed is True


class TestPartySlotModel:
    def test_tablename(self) -> None:
        assert PartySlot.__tablename__ == "party_slots"

    def test_instantiation(self) -> None:
        char_id = uuid.uuid4()
        creature_id = uuid.uuid4()
        slot = PartySlot(
            character_id=char_id,
            creature_id=creature_id,
            slot=0,
        )
        assert slot.character_id == char_id
        assert slot.creature_id == creature_id
        assert slot.slot == 0


class TestStarterSpeciesModel:
    def test_tablename(self) -> None:
        assert StarterSpecies.__tablename__ == "starter_species"

    def test_instantiation(self) -> None:
        species_id = uuid.uuid4()
        starter = StarterSpecies(
            species_id=species_id,
            display_order=1,
        )
        assert starter.species_id == species_id
        assert starter.display_order == 1

    def test_is_active_default(self) -> None:
        col = StarterSpecies.__table__.c.is_active
        assert col.default is not None
        assert col.default.arg is True


class TestPlayerCreatureCreateDTO:
    def test_valid_creation_with_ivs_and_evs(self) -> None:
        dto = PlayerCreatureCreateDTO(
            owner_character_id=uuid.uuid4(),
            species_id=uuid.uuid4(),
            iv_hp=31,
            iv_attack=25,
            iv_defense=20,
            iv_special_attack=15,
            iv_special_defense=10,
            iv_speed=5,
            ev_hp=252,
            ev_attack=252,
            ev_defense=4,
            current_hp=100,
            max_hp=100,
            attack=80,
            defense=70,
            special_attack=60,
            special_defense=50,
            speed=90,
        )
        assert dto.iv_hp == 31
        assert dto.ev_hp == 252
        assert dto.level == 1
        assert dto.nature == "hardy"


class TestPlayerCreatureReadDTO:
    def test_model_validate_from_dict(self) -> None:
        now = datetime.now(tz=UTC)
        data = {
            "id": uuid.uuid4(),
            "owner_character_id": uuid.uuid4(),
            "species_id": uuid.uuid4(),
            "nickname": None,
            "gender": "female",
            "is_shiny": False,
            "happiness": HAPPINESS_DEFAULT,
            "nature": "jolly",
            "level": 10,
            "experience": 1000,
            "held_item_id": None,
            "ability_id": None,
            "iv_hp": 15,
            "iv_attack": 20,
            "iv_defense": 10,
            "iv_special_attack": 25,
            "iv_special_defense": 30,
            "iv_speed": 31,
            "ev_hp": 0,
            "ev_attack": 100,
            "ev_defense": 0,
            "ev_special_attack": 0,
            "ev_special_defense": 0,
            "ev_speed": 0,
            "current_hp": 50,
            "max_hp": 55,
            "attack": 40,
            "defense": 35,
            "special_attack": 45,
            "special_defense": 50,
            "speed": 60,
            "created_at": now,
            "updated_at": now,
        }
        dto = PlayerCreatureReadDTO.model_validate(data)
        assert dto.nature == "jolly"
        assert dto.level == 10
        assert dto.iv_speed == 31
        assert dto.created_at == now


class TestPlayerCreatureGrantDTO:
    def test_optional_ivs_none(self) -> None:
        dto = PlayerCreatureGrantDTO(
            owner_character_id=uuid.uuid4(),
            species_id=uuid.uuid4(),
        )
        assert dto.iv_hp is None
        assert dto.iv_attack is None
        assert dto.iv_defense is None
        assert dto.iv_special_attack is None
        assert dto.iv_special_defense is None
        assert dto.iv_speed is None
        assert dto.level == 5


class TestConstants:
    def test_iv_max(self) -> None:
        assert MAX_IV_VALUE == 31

    def test_ev_per_stat_max(self) -> None:
        assert MAX_EV_PER_STAT == 252

    def test_ev_total_max(self) -> None:
        assert MAX_EV_TOTAL == 510

    def test_party_size(self) -> None:
        assert MAX_PARTY_SIZE == 6
