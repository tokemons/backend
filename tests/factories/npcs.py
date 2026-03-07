import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.npcs.dto import (
    DialogueChoiceInputDTO,
    DialogueNodeInputDTO,
    DialogueTreeCreateDTO,
    NPCCreateDTO,
    NPCReadDTO,
)

NPC_DEFAULTS: dict[str, Any] = {
    "slug": "nurse-joy",
    "name": "Nurse Joy",
    "npc_type": "healer",
    "map_id": uuid.uuid4(),
    "x": 5,
    "y": 3,
    "direction": "down",
    "is_active": True,
}


def build_npc_payload(**overrides: Any) -> dict[str, Any]:
    defaults = {**NPC_DEFAULTS, "map_id": str(NPC_DEFAULTS["map_id"])}
    defaults.update(overrides)
    if isinstance(defaults.get("map_id"), uuid.UUID):
        defaults["map_id"] = str(defaults["map_id"])
    return defaults


def build_npc_create_dto(**overrides: Any) -> NPCCreateDTO:
    defaults = {**NPC_DEFAULTS}
    defaults.update(overrides)
    return NPCCreateDTO(**defaults)


def build_npc_read_dto(**overrides: Any) -> NPCReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **NPC_DEFAULTS,
        "sprite_id": None,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return NPCReadDTO(**defaults)


def build_dialogue_tree_create_dto(**overrides: Any) -> DialogueTreeCreateDTO:
    nodes = overrides.pop("nodes", None)
    if nodes is None:
        nodes = [
            DialogueNodeInputDTO(
                node_key="greeting",
                text="Hello, traveler!",
                is_root=True,
                sort_order=0,
                choices=[
                    DialogueChoiceInputDTO(
                        to_node_key="heal",
                        label="Heal my team",
                        sort_order=0,
                    ),
                    DialogueChoiceInputDTO(
                        to_node_key=None,
                        label="Goodbye",
                        sort_order=1,
                    ),
                ],
            ),
            DialogueNodeInputDTO(
                node_key="heal",
                text="Your team is fully healed!",
                is_root=False,
                sort_order=1,
                choices=[
                    DialogueChoiceInputDTO(
                        to_node_key=None,
                        label="Thanks!",
                        sort_order=0,
                    ),
                ],
            ),
        ]
    return DialogueTreeCreateDTO(nodes=nodes, **overrides)
