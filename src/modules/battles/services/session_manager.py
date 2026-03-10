from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from uuid import UUID

    from src.modules.battles.engine.state import BattleSession


class BattleSessionManager:
    """In-memory store for active battle sessions (singleton)."""

    def __init__(self) -> None:
        self._sessions: dict[UUID, BattleSession] = {}
        self._character_battles: dict[UUID, UUID] = {}  # character_id -> battle_id

    def create_session(self, session: BattleSession) -> BattleSession:
        self._sessions[session.battle_id] = session
        self._character_battles[session.initiator_id] = session.battle_id
        if session.opponent_id is not None:
            self._character_battles[session.opponent_id] = session.battle_id
        return session

    def get_session(self, battle_id: UUID) -> BattleSession | None:
        return self._sessions.get(battle_id)

    def get_session_for_character(self, character_id: UUID) -> BattleSession | None:
        battle_id = self._character_battles.get(character_id)
        if battle_id is None:
            return None
        return self._sessions.get(battle_id)

    def remove_session(self, battle_id: UUID) -> None:
        session = self._sessions.pop(battle_id, None)
        if session is not None:
            self._character_battles.pop(session.initiator_id, None)
            if session.opponent_id is not None:
                self._character_battles.pop(session.opponent_id, None)

    def is_in_battle(self, character_id: UUID) -> bool:
        """BR-BTL-001: Check if character is already in a battle."""
        return character_id in self._character_battles


battle_session_manager = BattleSessionManager()
