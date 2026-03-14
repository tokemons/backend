from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from src.modules.quests.handlers import (
    handle_quest_creature_captured,
    handle_quest_creature_defeated,
    handle_quest_creature_level_up,
    handle_quest_item_acquired,
    handle_quest_item_used,
    handle_quest_map_visited,
    handle_quest_npc_talked,
    handle_quest_pvp_battle_won,
    handle_quest_trade_completed,
    handle_quest_trainer_defeated,
    handle_quest_zone_entered,
)

_PATCH_PROCESS = "src.modules.quests.handlers.process_event"
_PATCH_AUTO_START = "src.modules.quests.handlers.check_auto_start_quests"


class TestHandleCreatureCaptured:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.species_id = uuid.uuid4()
        event.map_id = uuid.uuid4()

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_creature_captured(event, session)

        expected_conditions = {
            "species_id": str(event.species_id),
            "map_id": str(event.map_id),
        }
        mock_process.assert_awaited_once_with(
            session,
            ["creature_capture"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["creature_capture"],
            event.character_id,
            expected_conditions,
        )

    async def test_no_map_id(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.species_id = uuid.uuid4()
        event.map_id = None

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_creature_captured(event, session)

        expected_conditions = {"species_id": str(event.species_id)}
        mock_process.assert_awaited_once_with(
            session,
            ["creature_capture"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["creature_capture"],
            event.character_id,
            expected_conditions,
        )


class TestHandleCreatureDefeated:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.species_id = uuid.uuid4()
        event.battle_id = uuid.uuid4()

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_creature_defeated(event, session)

        expected_conditions = {
            "species_id": str(event.species_id),
            "battle_id": str(event.battle_id),
        }
        mock_process.assert_awaited_once_with(
            session,
            ["creature_defeat"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["creature_defeat"],
            event.character_id,
            expected_conditions,
        )


class TestHandleCreatureLevelUp:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.species_id = uuid.uuid4()
        event.new_level = 15

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_creature_level_up(event, session)

        expected_conditions = {
            "species_id": str(event.species_id),
            "new_level": "15",
            "level": "15",
        }
        mock_process.assert_awaited_once_with(
            session,
            ["creature_level_up", "level_reach"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["creature_level_up", "level_reach"],
            event.character_id,
            expected_conditions,
        )


class TestHandlePvPBattleWon:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.opponent_character_id = uuid.uuid4()

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_pvp_battle_won(event, session)

        expected_conditions = {"opponent_character_id": str(event.opponent_character_id)}
        mock_process.assert_awaited_once_with(
            session,
            ["pvp_battle_win"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["pvp_battle_win"],
            event.character_id,
            expected_conditions,
        )


class TestHandleTrainerDefeated:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.npc_id = uuid.uuid4()

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_trainer_defeated(event, session)

        expected_conditions = {"npc_id": str(event.npc_id)}
        mock_process.assert_awaited_once_with(
            session,
            ["trainer_defeated"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["trainer_defeated"],
            event.character_id,
            expected_conditions,
        )


class TestHandleTradeCompleted:
    async def test_calls_process_and_auto_start_for_both_parties(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.initiator_character_id = uuid.uuid4()
        event.partner_character_id = uuid.uuid4()
        event.trade_id = uuid.uuid4()

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_trade_completed(event, session)

        expected_conditions = {"trade_id": str(event.trade_id)}

        assert mock_process.await_count == 2
        mock_process.assert_any_await(
            session,
            ["trade_complete"],
            event.initiator_character_id,
            expected_conditions,
        )
        mock_process.assert_any_await(
            session,
            ["trade_complete"],
            event.partner_character_id,
            expected_conditions,
        )

        assert mock_auto.await_count == 2
        mock_auto.assert_any_await(
            session,
            ["trade_complete"],
            event.initiator_character_id,
            expected_conditions,
        )
        mock_auto.assert_any_await(
            session,
            ["trade_complete"],
            event.partner_character_id,
            expected_conditions,
        )


class TestHandleZoneEntered:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.map_id = uuid.uuid4()

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_zone_entered(event, session)

        expected_conditions = {"map_id": str(event.map_id)}
        mock_process.assert_awaited_once_with(
            session,
            ["zone_enter"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["zone_enter"],
            event.character_id,
            expected_conditions,
        )


class TestHandleMapVisited:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.map_id = uuid.uuid4()

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_map_visited(event, session)

        expected_conditions = {"map_id": str(event.map_id)}
        mock_process.assert_awaited_once_with(
            session,
            ["map_visit"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["map_visit"],
            event.character_id,
            expected_conditions,
        )


class TestHandleItemAcquired:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.item_template_id = uuid.uuid4()
        event.quantity = 3

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_item_acquired(event, session)

        expected_conditions = {
            "item_template_id": str(event.item_template_id),
            "quantity": "3",
        }
        mock_process.assert_awaited_once_with(
            session,
            ["item_acquire", "item_collect"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["item_acquire", "item_collect"],
            event.character_id,
            expected_conditions,
        )


class TestHandleItemUsed:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.item_template_id = uuid.uuid4()

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_item_used(event, session)

        expected_conditions = {"item_template_id": str(event.item_template_id)}
        mock_process.assert_awaited_once_with(
            session,
            ["item_use"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["item_use"],
            event.character_id,
            expected_conditions,
        )


class TestHandleNpcTalked:
    async def test_calls_process_and_auto_start(self) -> None:
        session = AsyncMock()
        event = MagicMock()
        event.character_id = uuid.uuid4()
        event.npc_id = uuid.uuid4()

        with (
            patch(_PATCH_PROCESS) as mock_process,
            patch(_PATCH_AUTO_START) as mock_auto,
        ):
            await handle_quest_npc_talked(event, session)

        expected_conditions = {"npc_id": str(event.npc_id)}
        mock_process.assert_awaited_once_with(
            session,
            ["npc_talk", "talk_to_npc"],
            event.character_id,
            expected_conditions,
        )
        mock_auto.assert_awaited_once_with(
            session,
            ["npc_talk", "talk_to_npc"],
            event.character_id,
            expected_conditions,
        )
