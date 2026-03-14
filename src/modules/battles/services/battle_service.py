from __future__ import annotations

import random
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.battles.constants import BattleAction, BattleStatus, BattleType
from src.modules.battles.dto import (
    BattleCreateDTO,
    BattleListDTO,
    BattleReadDTO,
    BattleTurnCreateDTO,
    BattleTurnReadDTO,
    SubmitActionDTO,
)
from src.modules.battles.engine.abilities import apply_on_entry_ability
from src.modules.battles.engine.state import BattleSession, BattleStartResult, TurnAction
from src.modules.battles.engine.turn_resolver import calculate_escape_chance, resolve_turn
from src.modules.battles.repositories import BattleRepository, BattleTurnRepository
from src.modules.battles.services.creature_loader import load_player_creature_state, load_wild_creature_state
from src.modules.creature_species.repositories import MoveRepository
from src.modules.player_creatures.repositories import CreatureMoveRepository

if TYPE_CHECKING:
    import uuid
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.events.bus import EventBus
    from src.core.types.repositories import PaginatedResult
    from src.modules.battles.engine.state import TurnEvent, TurnResult
    from src.modules.battles.services.session_manager import BattleSessionManager

# ── Battle Start ──


async def start_battle(
    session: AsyncSession,
    session_manager: BattleSessionManager,
    initiator_character_id: uuid.UUID,
    initiator_creature_id: uuid.UUID,
    opponent_creature_id: uuid.UUID,
    battle_type: BattleType,
    opponent_character_id: uuid.UUID | None = None,
    map_id: uuid.UUID | None = None,
) -> BattleStartResult:
    """Start a new battle. Creates DB record and in-memory session."""
    # BR-BTL-001: No active battles
    if session_manager.is_in_battle(initiator_character_id):
        msg = "Character is already in a battle"
        raise ConflictError(msg)

    if opponent_character_id is not None and session_manager.is_in_battle(opponent_character_id):
        msg = "Opponent is already in a battle"
        raise ConflictError(msg)

    # Load creature states
    initiator_state = await load_player_creature_state(session, initiator_creature_id)

    # BR-BTL-002: HP > 0
    if initiator_state.current_hp <= 0:
        msg = "Initiator creature has no HP"
        raise ValidationError(msg)

    if battle_type == BattleType.WILD:
        opponent_state = await load_wild_creature_state(session, opponent_creature_id)
    else:
        opponent_state = await load_player_creature_state(session, opponent_creature_id)

    if opponent_state.current_hp <= 0:
        msg = "Opponent creature has no HP"
        raise ValidationError(msg)

    # Create DB record
    repo = BattleRepository(session)
    now = datetime.now(tz=UTC)
    battle_dto = BattleCreateDTO(
        initiator_character_id=initiator_character_id,
        opponent_character_id=opponent_character_id,
        initiator_creature_id=initiator_creature_id,
        opponent_creature_id=opponent_creature_id,
        map_id=map_id,
        battle_type=battle_type,
        started_at=now,
    )
    battle_read = await repo.save(battle_dto)

    # Create in-memory session
    battle_session = BattleSession(
        battle_id=battle_read.id,
        battle_type=battle_type,
        initiator_id=initiator_character_id,
        opponent_id=opponent_character_id,
        initiator_state=initiator_state,
        opponent_state=opponent_state,
    )
    session_manager.create_session(battle_session)

    # Apply on-entry abilities (side effects modify creature states)
    entry_events = apply_on_entry_ability(initiator_state, opponent_state)
    entry_events.extend(apply_on_entry_ability(opponent_state, initiator_state))

    return BattleStartResult(battle=battle_read, entry_events=entry_events)


# ── Submit Action ──


def _generate_wild_action() -> TurnAction:
    """Generate a simple attack action for wild/pve opponents."""
    return TurnAction(
        action=BattleAction.ATTACK,
        move_power=random.randint(40, 80),
        move_type="normal",
        move_category=random.choice(["physical", "special"]),
    )


async def _resolve_move_action(
    session: AsyncSession,
    creature_id: uuid.UUID,
    action_dto: SubmitActionDTO,
) -> TurnAction:
    """Resolve a player action into a TurnAction, loading move data from DB."""
    if action_dto.action != "attack" or action_dto.move_id is None:
        return TurnAction(action=BattleAction(action_dto.action))

    move_id = action_dto.move_id

    # Verify creature knows this move and has PP
    creature_move_repo = CreatureMoveRepository(session)
    creature_move = await creature_move_repo.get_by_creature_and_move(creature_id, move_id)
    if creature_move is None:
        msg = "Creature does not know this move"
        raise ValidationError(msg)

    if creature_move.current_pp <= 0:
        msg = "Move has no PP remaining"
        raise ValidationError(msg)

    # Decrement PP (committed after submit_action returns)
    creature_move.current_pp -= 1
    await session.flush()

    # Load move template for power/type/category
    move_repo = MoveRepository(session)
    move = await move_repo.get_by_id(move_id)
    if move is None:
        msg = "Move not found"
        raise ValidationError(msg)

    return TurnAction(
        action=BattleAction.ATTACK,
        move_id=move.id,
        move_power=move.power,
        move_type=move.move_type.value,
        move_category=move.category.value,
    )


def _get_creature_id_for_participant(
    battle_session: BattleSession,
    character_id: uuid.UUID,
) -> uuid.UUID:
    """Get the creature_id for a battle participant."""
    if character_id == battle_session.initiator_id:
        if battle_session.initiator_state is None:
            msg = "Invalid battle state"
            raise ValidationError(msg)
        return battle_session.initiator_state.creature_id
    if character_id == battle_session.opponent_id:
        if battle_session.opponent_state is None:
            msg = "Invalid battle state"
            raise ValidationError(msg)
        return battle_session.opponent_state.creature_id
    msg = "Character is not a participant in this battle"
    raise NotFoundError(msg)


async def submit_action(
    session: AsyncSession,
    session_manager: BattleSessionManager,
    event_bus: EventBus,
    character_id: uuid.UUID,
    action_dto: SubmitActionDTO,
) -> TurnResult | None:
    """Submit a battle action. Returns TurnResult if both actions submitted, None if waiting."""
    battle_session = session_manager.get_session_for_character(character_id)
    if battle_session is None:
        msg = "No active battle found"
        raise NotFoundError(msg)

    creature_id = _get_creature_id_for_participant(battle_session, character_id)
    turn_action = await _resolve_move_action(session, creature_id, action_dto)

    # Store action for the correct side
    if character_id == battle_session.initiator_id:
        battle_session.initiator_action = turn_action
    else:
        battle_session.opponent_action = turn_action

    # Auto-generate opponent action for wild/pve
    if battle_session.battle_type in (BattleType.WILD, BattleType.PVE) and battle_session.opponent_action is None:
        battle_session.opponent_action = _generate_wild_action()

    # Both actions submitted?
    if battle_session.initiator_action is None or battle_session.opponent_action is None:
        return None

    # Capture action values before resolve_turn (it clears actions for non-ending turns)
    initiator_action_str = battle_session.initiator_action.action.value
    opponent_action_str = battle_session.opponent_action.action.value
    initiator_move_id = battle_session.initiator_action.move_id
    opponent_move_id = battle_session.opponent_action.move_id

    # Resolve turn
    turn_result = resolve_turn(battle_session)

    # Persist turn
    turn_repo = BattleTurnRepository(session)
    await turn_repo.save(
        BattleTurnCreateDTO(
            battle_id=battle_session.battle_id,
            turn_number=battle_session.turn_number,
            initiator_action=initiator_action_str,
            opponent_action=opponent_action_str,
            initiator_move_id=initiator_move_id,
            opponent_move_id=opponent_move_id,
            events=[e.to_dict() for e in turn_result.events],
        )
    )

    # Update battle total_turns
    battle_repo = BattleRepository(session)
    battle = await battle_repo.get_by_id(battle_session.battle_id)
    if battle is not None:
        battle.total_turns = battle_session.turn_number

    # Handle battle end
    if turn_result.battle_ended:
        status = BattleStatus.FINISHED
        await _end_battle(
            session,
            session_manager,
            battle_session,
            turn_result.winner_character_id,
            status,
        )

        # Emit BattleCompleted (same pattern as forfeit_battle)
        if turn_result.winner_character_id is not None:
            loser_id = (
                battle_session.opponent_id
                if turn_result.winner_character_id == battle_session.initiator_id
                else battle_session.initiator_id
            )
            if loser_id is not None:
                from src.core.events.events import BattleCompleted

                await event_bus.emit(
                    BattleCompleted(
                        battle_id=battle_session.battle_id,
                        winner_character_id=turn_result.winner_character_id,
                        loser_character_id=loser_id,
                        battle_type=battle_session.battle_type.value,
                    ),
                    session,
                )

    return turn_result


# ── Forfeit ──


async def forfeit_battle(
    session: AsyncSession,
    session_manager: BattleSessionManager,
    event_bus: EventBus,
    character_id: uuid.UUID,
) -> BattleReadDTO:
    """Forfeit the current battle."""
    battle_session = session_manager.get_session_for_character(character_id)
    if battle_session is None:
        msg = "No active battle found"
        raise NotFoundError(msg)

    # Determine winner (the other player)
    if character_id == battle_session.initiator_id:
        winner_id = battle_session.opponent_id
    else:
        winner_id = battle_session.initiator_id

    await _end_battle(
        session,
        session_manager,
        battle_session,
        winner_id,
        BattleStatus.FORFEIT,
    )

    # Emit events
    if winner_id is not None:
        from src.core.events.events import BattleCompleted

        await event_bus.emit(
            BattleCompleted(
                battle_id=battle_session.battle_id,
                winner_character_id=winner_id,
                loser_character_id=character_id,
                battle_type=battle_session.battle_type.value,
            ),
            session,
        )

    return await get_battle_details(session, battle_session.battle_id, character_id)


# ── Run (Escape) ──


async def attempt_run(
    session: AsyncSession,
    session_manager: BattleSessionManager,
    character_id: uuid.UUID,
) -> tuple[bool, float]:
    """Attempt to run from a wild battle. Returns (success, escape_chance)."""
    battle_session = session_manager.get_session_for_character(character_id)
    if battle_session is None:
        msg = "No active battle found"
        raise NotFoundError(msg)

    if battle_session.battle_type != BattleType.WILD:
        msg = "Can only run from wild battles"
        raise ValidationError(msg)

    if battle_session.initiator_state is None or battle_session.opponent_state is None:
        msg = "Invalid battle state"
        raise ValidationError(msg)

    battle_session.escape_attempts += 1
    player_speed = battle_session.initiator_state.base_stats.get("speed", 0)
    opponent_speed = battle_session.opponent_state.base_stats.get("speed", 0)

    escape_chance = calculate_escape_chance(player_speed, opponent_speed, battle_session.escape_attempts)
    success = random.random() < escape_chance

    if success:
        await _end_battle(
            session,
            session_manager,
            battle_session,
            winner_character_id=None,
            status=BattleStatus.CANCELLED,
        )

    return success, escape_chance


# ── End Battle (internal) ──


async def _end_battle(
    session: AsyncSession,
    session_manager: BattleSessionManager,
    battle_session: BattleSession,
    winner_character_id: uuid.UUID | None,
    status: BattleStatus,
) -> None:
    """Update battle record, persist creature HP, remove session."""
    repo = BattleRepository(session)
    battle = await repo.get_by_id(battle_session.battle_id)
    if battle is None:
        return

    battle.status = status
    battle.winner_character_id = winner_character_id
    battle.ended_at = datetime.now(tz=UTC)
    battle.total_turns = battle_session.turn_number
    await repo.save(battle)

    # Persist creature HP changes
    await _persist_creature_hp(session, battle_session)

    # Remove in-memory session
    session_manager.remove_session(battle_session.battle_id)


async def _persist_creature_hp(
    session: AsyncSession,
    battle_session: BattleSession,
) -> None:
    """Persist current HP back to DB for player creatures."""
    from sqlalchemy import select

    from src.modules.player_creatures.models import PlayerCreature

    if battle_session.initiator_state is not None:
        query = select(PlayerCreature).where(
            PlayerCreature.id == battle_session.initiator_state.creature_id,
        )
        result = await session.execute(query)
        creature = result.scalar_one_or_none()
        if creature is not None:
            creature.current_hp = battle_session.initiator_state.current_hp

    # Only persist opponent HP for player-owned creatures
    if battle_session.opponent_state is not None and battle_session.battle_type != BattleType.WILD:
        query = select(PlayerCreature).where(
            PlayerCreature.id == battle_session.opponent_state.creature_id,
        )
        result = await session.execute(query)
        creature = result.scalar_one_or_none()
        if creature is not None:
            creature.current_hp = battle_session.opponent_state.current_hp


# ── Read Operations ──


async def get_battle_details(
    session: AsyncSession,
    battle_id: uuid.UUID,
    character_id: uuid.UUID,
) -> BattleReadDTO:
    """Get battle details, verifying participation."""
    repo = BattleRepository(session)
    battle = await repo.get_by_id_for_character(battle_id, character_id)
    if battle is None:
        msg = "Battle not found"
        raise NotFoundError(msg)
    return BattleReadDTO.model_validate(battle)


async def get_battle_history(
    session: AsyncSession,
    character_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[BattleListDTO]:
    repo = BattleRepository(session)
    return await repo.get_history_paginated(character_id, limit=limit, offset=offset)


async def get_battle_turns(
    session: AsyncSession,
    battle_id: uuid.UUID,
    character_id: uuid.UUID,
) -> Sequence[BattleTurnReadDTO]:
    """Get all turns for a battle, verifying participation."""
    battle_repo = BattleRepository(session)
    battle = await battle_repo.get_by_id_for_character(battle_id, character_id)
    if battle is None:
        msg = "Battle not found"
        raise NotFoundError(msg)

    turn_repo = BattleTurnRepository(session)
    return await turn_repo.get_turns_for_battle(battle_id)


# ── Battle State Payload (DRY: used by WS push, reconnect, REST) ──


async def build_battle_state_payload(
    session: AsyncSession,
    battle_session: BattleSession,
    character_id: uuid.UUID,
    entry_events: list[TurnEvent] | None = None,
) -> dict[str, object]:
    """Build personalized battle state payload for a participant.

    Includes moves with PP for 'your' creature, hides moves for opponent.
    """
    from src.modules.battles.dto import BattleStateDTO, CreatureBattleViewDTO, MoveSlotDTO

    # Determine which side is "yours"
    if character_id == battle_session.initiator_id:
        your_state = battle_session.initiator_state
        opp_state = battle_session.opponent_state
    else:
        your_state = battle_session.opponent_state
        opp_state = battle_session.initiator_state

    if your_state is None or opp_state is None:
        msg = "Invalid battle state"
        raise ValidationError(msg)

    # Load moves for your creature
    move_repo = CreatureMoveRepository(session)
    creature_moves = await move_repo.get_by_creature(your_state.creature_id)

    move_slots: list[MoveSlotDTO] = []
    if creature_moves:
        move_ids = {cm.move_id for cm in creature_moves}
        species_move_repo = MoveRepository(session)
        moves = await species_move_repo.get_by_ids(move_ids)
        move_map = {m.id: m for m in moves}

        for cm in creature_moves:
            move = move_map.get(cm.move_id)
            if move is None:
                continue
            move_slots.append(
                MoveSlotDTO(
                    move_id=cm.move_id,
                    name=move.name,
                    move_type=move.move_type,
                    category=move.category,
                    power=move.power,
                    current_pp=cm.current_pp,
                    max_pp=cm.max_pp,
                )
            )

    your_creature = CreatureBattleViewDTO(
        creature_id=your_state.creature_id,
        species_id=your_state.species_id,
        level=your_state.level,
        current_hp=your_state.current_hp,
        max_hp=your_state.max_hp,
        types=your_state.types,
        status_effect=your_state.status_effect.value if your_state.status_effect else None,
        moves=move_slots,
    )

    opponent_creature = CreatureBattleViewDTO(
        creature_id=opp_state.creature_id,
        species_id=opp_state.species_id,
        level=opp_state.level,
        current_hp=opp_state.current_hp,
        max_hp=opp_state.max_hp,
        types=opp_state.types,
        status_effect=opp_state.status_effect.value if opp_state.status_effect else None,
        moves=None,
    )

    state_dto = BattleStateDTO(
        battle_id=battle_session.battle_id,
        status=BattleStatus.ACTIVE,
        battle_type=battle_session.battle_type,
        weather=battle_session.weather.value,
        turn_number=battle_session.turn_number,
        your_creature=your_creature,
        opponent_creature=opponent_creature,
        entry_events=[e.to_dict() for e in entry_events] if entry_events is not None else [],
    )
    return state_dto.model_dump(mode="json")
