import uuid

import pytest
from pydantic import ValidationError

from src.modules.npcs.dto import DialogueNodeInputDTO, DialogueTreeCreateDTO, NPCCreateDTO


class TestDialogueTreeCreateDTO:
    def test_dialogue_tree_no_nodes_rejected(self) -> None:
        with pytest.raises(ValidationError):
            DialogueTreeCreateDTO(nodes=[])

    def test_dialogue_tree_duplicate_keys_rejected(self) -> None:
        with pytest.raises(ValidationError, match="Duplicate node_key"):
            DialogueTreeCreateDTO(
                nodes=[
                    DialogueNodeInputDTO(node_key="greeting", text="Hi", is_root=True),
                    DialogueNodeInputDTO(node_key="greeting", text="Hello", is_root=False),
                ],
            )


class TestNPCCreateDTO:
    def test_npc_create_negative_coords(self) -> None:
        with pytest.raises(ValidationError):
            NPCCreateDTO(
                slug="test-npc",
                name="Test NPC",
                map_id=uuid.uuid4(),
                x=-1,
                y=0,
            )
