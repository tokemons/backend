import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from src.modules.quests.constants import RewardType
from src.modules.quests.services.quest_reward_service import grant_rewards

_PATCH_REWARD_REPO = "src.modules.quests.services.quest_reward_service.QuestRewardRepository"
_PATCH_CREDIT = "src.modules.quests.services.quest_reward_service.credit"
_PATCH_ADD_INVENTORY = "src.modules.quests.services.quest_reward_service.add_to_inventory"
_PATCH_GRANT_CREATURE = "src.modules.quests.services.quest_reward_service.grant_creature"


def _make_reward(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "quest_id": uuid.uuid4(),
        "reward_type": RewardType.CURRENCY,
        "currency_code": "GOLD",
        "currency_amount": 100,
        "item_template_id": None,
        "item_quantity": None,
        "creature_species_id": None,
        "creature_level": None,
        "branch_id": None,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_player_quest(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "quest_id": uuid.uuid4(),
        "selected_branch_id": None,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


class TestGrantRewards:
    async def test_grants_currency_reward(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        pq = _make_player_quest()

        reward = _make_reward(reward_type=RewardType.CURRENCY, currency_code="GOLD", currency_amount=500)
        reward_repo = AsyncMock()
        reward_repo.get_rewards_for_quest.return_value = [reward]

        with (
            patch(_PATCH_REWARD_REPO, return_value=reward_repo),
            patch(_PATCH_CREDIT) as mock_credit,
        ):
            granted = await grant_rewards(session, pq, char_id)

        assert len(granted) == 1
        assert granted[0].reward_type == RewardType.CURRENCY
        assert "500" in granted[0].description
        mock_credit.assert_awaited_once()

    async def test_grants_item_reward(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        pq = _make_player_quest()

        reward = _make_reward(
            reward_type=RewardType.ITEM,
            item_template_id=uuid.uuid4(),
            item_quantity=3,
            currency_code=None,
            currency_amount=None,
        )
        reward_repo = AsyncMock()
        reward_repo.get_rewards_for_quest.return_value = [reward]

        with (
            patch(_PATCH_REWARD_REPO, return_value=reward_repo),
            patch(_PATCH_ADD_INVENTORY) as mock_inv,
        ):
            granted = await grant_rewards(session, pq, char_id)

        assert len(granted) == 1
        assert granted[0].reward_type == RewardType.ITEM
        mock_inv.assert_awaited_once()

    async def test_grants_creature_reward(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        pq = _make_player_quest()

        reward = _make_reward(
            reward_type=RewardType.CREATURE,
            creature_species_id=uuid.uuid4(),
            creature_level=10,
            currency_code=None,
            currency_amount=None,
        )
        reward_repo = AsyncMock()
        reward_repo.get_rewards_for_quest.return_value = [reward]

        with (
            patch(_PATCH_REWARD_REPO, return_value=reward_repo),
            patch(_PATCH_GRANT_CREATURE) as mock_grant,
        ):
            granted = await grant_rewards(session, pq, char_id)

        assert len(granted) == 1
        assert granted[0].reward_type == RewardType.CREATURE
        mock_grant.assert_awaited_once()

    async def test_filters_branch_specific_rewards(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        pq = _make_player_quest(selected_branch_id="path_a")

        reward_a = _make_reward(branch_id="path_a", currency_code="GOLD", currency_amount=100)
        reward_b = _make_reward(branch_id="path_b", currency_code="GOLD", currency_amount=200)
        reward_repo = AsyncMock()
        reward_repo.get_rewards_for_quest.return_value = [reward_a, reward_b]

        with (
            patch(_PATCH_REWARD_REPO, return_value=reward_repo),
            patch(_PATCH_CREDIT) as mock_credit,
        ):
            granted = await grant_rewards(session, pq, char_id)

        assert len(granted) == 1
        assert "100" in granted[0].description
        mock_credit.assert_awaited_once()

    async def test_no_rewards(self) -> None:
        session = AsyncMock()
        char_id = uuid.uuid4()
        pq = _make_player_quest()

        reward_repo = AsyncMock()
        reward_repo.get_rewards_for_quest.return_value = []

        with patch(_PATCH_REWARD_REPO, return_value=reward_repo):
            granted = await grant_rewards(session, pq, char_id)

        assert granted == []
