import uuid

import pytest
from pydantic import ValidationError as PydanticValidationError

from src.modules.quests.constants import RewardType
from src.modules.quests.dto import QuestRewardCreateDTO


class TestQuestRewardCreateDTOValidator:
    """Lines 73-86: validate_reward_fields model_validator."""

    def test_currency_reward_valid(self) -> None:
        dto = QuestRewardCreateDTO(
            reward_type=RewardType.CURRENCY,
            currency_code="GOLD",
            currency_amount=100,
        )
        assert dto.currency_code == "GOLD"
        assert dto.currency_amount == 100

    def test_currency_reward_missing_code_raises(self) -> None:
        with pytest.raises(PydanticValidationError, match="currency_code and currency_amount"):
            QuestRewardCreateDTO(
                reward_type=RewardType.CURRENCY,
                currency_code=None,
                currency_amount=100,
            )

    def test_currency_reward_missing_amount_raises(self) -> None:
        with pytest.raises(PydanticValidationError, match="currency_code and currency_amount"):
            QuestRewardCreateDTO(
                reward_type=RewardType.CURRENCY,
                currency_code="GOLD",
                currency_amount=None,
            )

    def test_item_reward_valid(self) -> None:
        item_id = uuid.uuid4()
        dto = QuestRewardCreateDTO(
            reward_type=RewardType.ITEM,
            item_template_id=item_id,
            item_quantity=5,
        )
        assert dto.item_template_id == item_id
        assert dto.item_quantity == 5

    def test_item_reward_missing_template_raises(self) -> None:
        with pytest.raises(PydanticValidationError, match="item_template_id and item_quantity"):
            QuestRewardCreateDTO(
                reward_type=RewardType.ITEM,
                item_template_id=None,
                item_quantity=5,
            )

    def test_item_reward_missing_quantity_raises(self) -> None:
        with pytest.raises(PydanticValidationError, match="item_template_id and item_quantity"):
            QuestRewardCreateDTO(
                reward_type=RewardType.ITEM,
                item_template_id=uuid.uuid4(),
                item_quantity=None,
            )

    def test_creature_reward_valid(self) -> None:
        species_id = uuid.uuid4()
        dto = QuestRewardCreateDTO(
            reward_type=RewardType.CREATURE,
            creature_species_id=species_id,
            creature_level=10,
        )
        assert dto.creature_species_id == species_id
        assert dto.creature_level == 10

    def test_creature_reward_missing_species_raises(self) -> None:
        with pytest.raises(PydanticValidationError, match="creature_species_id and creature_level"):
            QuestRewardCreateDTO(
                reward_type=RewardType.CREATURE,
                creature_species_id=None,
                creature_level=10,
            )

    def test_creature_reward_missing_level_raises(self) -> None:
        with pytest.raises(PydanticValidationError, match="creature_species_id and creature_level"):
            QuestRewardCreateDTO(
                reward_type=RewardType.CREATURE,
                creature_species_id=uuid.uuid4(),
                creature_level=None,
            )
