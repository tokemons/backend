import uuid

import pytest
from pydantic import ValidationError

from src.modules.player_creatures.dto import PartyAddDTO, PlayerCreatureCreateDTO


class TestPartyAddDTO:
    @pytest.mark.parametrize("slot", [0, 1, 2, 3, 4, 5], ids=[f"slot_{i}" for i in range(6)])
    def test_party_add_slot_valid(self, slot: int) -> None:
        dto = PartyAddDTO(creature_id=uuid.uuid4(), slot=slot)
        assert dto.slot == slot

    def test_party_add_slot_rejected(self) -> None:
        with pytest.raises(ValidationError):
            PartyAddDTO(creature_id=uuid.uuid4(), slot=6)


class TestPlayerCreatureCreateDTO:
    @pytest.mark.parametrize("iv_value", [0, 15, 31], ids=["min", "mid", "max"])
    def test_creature_create_iv_valid(self, iv_value: int) -> None:
        dto = PlayerCreatureCreateDTO(
            owner_character_id=uuid.uuid4(),
            species_id=uuid.uuid4(),
            iv_hp=iv_value,
            iv_attack=iv_value,
            iv_defense=iv_value,
            iv_special_attack=iv_value,
            iv_special_defense=iv_value,
            iv_speed=iv_value,
            current_hp=20,
            max_hp=20,
            attack=10,
            defense=10,
            special_attack=10,
            special_defense=10,
            speed=10,
        )
        assert dto.iv_hp == iv_value

    def test_creature_create_iv_boundary_rejected(self) -> None:
        with pytest.raises(ValidationError):
            PlayerCreatureCreateDTO(
                owner_character_id=uuid.uuid4(),
                species_id=uuid.uuid4(),
                iv_hp=32,
                current_hp=20,
                max_hp=20,
                attack=10,
                defense=10,
                special_attack=10,
                special_defense=10,
                speed=10,
            )

    def test_creature_create_level_zero(self) -> None:
        with pytest.raises(ValidationError):
            PlayerCreatureCreateDTO(
                owner_character_id=uuid.uuid4(),
                species_id=uuid.uuid4(),
                level=0,
                current_hp=20,
                max_hp=20,
                attack=10,
                defense=10,
                special_attack=10,
                special_defense=10,
                speed=10,
            )
