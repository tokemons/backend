from typing import TYPE_CHECKING

from src.modules.currency.dto import CurrencyOperationDTO
from src.modules.currency.services import credit
from src.modules.inventory.services import add_to_inventory
from src.modules.player_creatures.dto import PlayerCreatureGrantDTO
from src.modules.player_creatures.services import grant_creature
from src.modules.quests.constants import RewardType
from src.modules.quests.dto import GrantedRewardDTO
from src.modules.quests.repositories import QuestRewardRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.modules.quests.models import PlayerQuest


async def grant_rewards(
    session: "AsyncSession",
    player_quest: "PlayerQuest",
    character_id: "uuid.UUID",
) -> list[GrantedRewardDTO]:
    """BR-007/009: Grant rewards for a completed quest. Branch-specific rewards filtered."""
    reward_repo = QuestRewardRepository(session)
    rewards = await reward_repo.get_rewards_for_quest(player_quest.quest_id)

    granted: list[GrantedRewardDTO] = []

    for reward in rewards:
        # BR-009: Filter branch-specific rewards
        if reward.branch_id is not None and reward.branch_id != player_quest.selected_branch_id:
            continue

        if reward.reward_type == RewardType.CURRENCY and reward.currency_code and reward.currency_amount:
            await credit(
                session,
                CurrencyOperationDTO(
                    character_id=character_id,
                    currency_code=reward.currency_code,
                    amount=reward.currency_amount,
                    reason=f"Quest reward: {player_quest.quest_id}",
                    reference_type="quest",
                    reference_id=player_quest.id,
                ),
            )
            granted.append(
                GrantedRewardDTO(
                    reward_type=RewardType.CURRENCY,
                    description=f"{reward.currency_amount} {reward.currency_code}",
                )
            )

        elif reward.reward_type == RewardType.ITEM and reward.item_template_id and reward.item_quantity:
            await add_to_inventory(
                session,
                character_id,
                reward.item_template_id,
                reward.item_quantity,
            )
            granted.append(
                GrantedRewardDTO(
                    reward_type=RewardType.ITEM,
                    description=f"{reward.item_quantity}x item",
                )
            )

        elif reward.reward_type == RewardType.CREATURE and reward.creature_species_id and reward.creature_level:
            await grant_creature(
                session,
                PlayerCreatureGrantDTO(
                    owner_character_id=character_id,
                    species_id=reward.creature_species_id,
                    level=reward.creature_level,
                ),
            )
            granted.append(
                GrantedRewardDTO(
                    reward_type=RewardType.CREATURE,
                    description=f"Level {reward.creature_level} creature",
                )
            )

    return granted
