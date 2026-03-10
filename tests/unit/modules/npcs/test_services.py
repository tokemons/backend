import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.npcs import services
from src.modules.npcs.constants import TimePeriod
from src.modules.npcs.dto import (
    DialogueChoiceInputDTO,
    DialogueNodeInputDTO,
    DialogueTreeCreateDTO,
    NPCUpdateDTO,
)
from src.modules.npcs.models import NPC, DialogueChoice, DialogueNode
from tests.factories.npcs import build_npc_create_dto, build_npc_read_dto

_NOW = datetime.now(tz=UTC)
_PATCH_NPC = "src.modules.npcs.services.NPCRepository"
_PATCH_NODE = "src.modules.npcs.services.DialogueNodeRepository"
_PATCH_CHOICE = "src.modules.npcs.services.DialogueChoiceRepository"


def _make_npc(**kwargs: object) -> NPC:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": "nurse-joy",
        "name": "Nurse Joy",
        "npc_type": "healer",
        "map_id": uuid.uuid4(),
        "x": 5,
        "y": 3,
        "direction": "down",
        "is_active": True,
        "created_at": _NOW,
        "updated_at": _NOW,
    }
    defaults.update(kwargs)
    return NPC(**defaults)


class TestNPCServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.npc_repo = AsyncMock()
        self.node_repo = AsyncMock()
        self.choice_repo = AsyncMock()

    # ── Create ────────────────────────────────────────────

    async def test_create_npc_valid(self) -> None:
        self.npc_repo.get_by_slug.return_value = None
        expected = build_npc_read_dto()
        self.npc_repo.save.return_value = expected

        data = build_npc_create_dto()
        with patch(_PATCH_NPC, return_value=self.npc_repo):
            result = await services.create_npc(self.session, data)

        assert result == expected
        self.npc_repo.save.assert_awaited_once_with(data)

    async def test_create_npc_duplicate_slug(self) -> None:
        self.npc_repo.get_by_slug.return_value = NPC(slug="nurse-joy")
        data = build_npc_create_dto()
        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            pytest.raises(ConflictError, match="slug"),
        ):
            await services.create_npc(self.session, data)

    # ── Get ───────────────────────────────────────────────

    async def test_get_npc_by_id_not_found(self) -> None:
        self.npc_repo.get_by_id_or_raise.side_effect = NotFoundError("NPC not found")
        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_npc_by_id(self.session, uuid.uuid4())

    async def test_get_npc_by_slug(self) -> None:
        npc = _make_npc()
        self.npc_repo.get_by_slug.return_value = npc

        with patch(_PATCH_NPC, return_value=self.npc_repo):
            result = await services.get_npc_by_slug(self.session, "nurse-joy")

        assert result.slug == "nurse-joy"

    async def test_get_npc_by_slug_not_found(self) -> None:
        self.npc_repo.get_by_slug.return_value = None
        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            pytest.raises(NotFoundError, match="slug"),
        ):
            await services.get_npc_by_slug(self.session, "nonexistent")

    async def test_get_active_npcs_for_map(self) -> None:
        items = [build_npc_read_dto(slug="npc-1"), build_npc_read_dto(slug="npc-2")]
        paginated = PaginatedResult(items=items, total=2)
        self.npc_repo.get_active_npcs_for_map.return_value = paginated

        with patch(_PATCH_NPC, return_value=self.npc_repo):
            result = await services.get_active_npcs_for_map(self.session, uuid.uuid4(), limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2

    # ── Update ────────────────────────────────────────────

    async def test_update_npc_slug_conflict(self) -> None:
        existing_npc = _make_npc(slug="old-slug")
        self.npc_repo.get_by_id_or_raise.return_value = existing_npc
        self.npc_repo.get_by_slug.return_value = NPC(slug="taken-slug")

        data = NPCUpdateDTO(
            slug="taken-slug",
            name="New",
            map_id=uuid.uuid4(),
            x=0,
            y=0,
        )
        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            pytest.raises(ConflictError, match="slug"),
        ):
            await services.update_npc(self.session, existing_npc.id, data)

    # ── Delete ────────────────────────────────────────────

    async def test_delete_npc_not_found(self) -> None:
        self.npc_repo.get_by_id_or_raise.side_effect = NotFoundError("NPC not found")
        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            pytest.raises(NotFoundError),
        ):
            await services.delete_npc(self.session, uuid.uuid4())

    # ── Dialogue Upsert ──────────────────────────────────

    async def test_upsert_dialogue_invalid_ref(self) -> None:
        self.npc_repo.get_by_id_or_raise.return_value = NPC(id=uuid.uuid4())
        tree = DialogueTreeCreateDTO(
            nodes=[
                DialogueNodeInputDTO(
                    node_key="root",
                    text="Hi",
                    is_root=True,
                    choices=[
                        DialogueChoiceInputDTO(
                            to_node_key="nonexistent",
                            label="Go",
                        ),
                    ],
                ),
            ],
        )
        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            patch(_PATCH_CHOICE, return_value=self.choice_repo),
            pytest.raises(ValidationError, match="unknown node_key"),
        ):
            await services.upsert_dialogue_tree(self.session, uuid.uuid4(), tree)

    async def test_upsert_dialogue_no_root(self) -> None:
        self.npc_repo.get_by_id_or_raise.return_value = NPC(id=uuid.uuid4())
        tree = DialogueTreeCreateDTO(
            nodes=[
                DialogueNodeInputDTO(
                    node_key="node1",
                    text="Hi",
                    is_root=False,
                ),
            ],
        )
        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            patch(_PATCH_CHOICE, return_value=self.choice_repo),
            pytest.raises(ValidationError, match="root"),
        ):
            await services.upsert_dialogue_tree(self.session, uuid.uuid4(), tree)

    # ── Update (additional) ────────────────────────────────

    async def test_update_npc_same_slug_no_conflict(self) -> None:
        existing_npc = _make_npc(slug="nurse-joy")
        self.npc_repo.get_by_id_or_raise.return_value = existing_npc
        expected = build_npc_read_dto(slug="nurse-joy", name="Updated Joy")
        self.npc_repo.save.return_value = expected

        data = NPCUpdateDTO(
            slug="nurse-joy",
            name="Updated Joy",
            map_id=existing_npc.map_id,
            x=5,
            y=3,
        )
        with patch(_PATCH_NPC, return_value=self.npc_repo):
            result = await services.update_npc(self.session, existing_npc.id, data)

        assert result.name == "Updated Joy"
        self.npc_repo.get_by_slug.assert_not_awaited()

    async def test_update_npc_success(self) -> None:
        existing_npc = _make_npc(slug="old-slug")
        self.npc_repo.get_by_id_or_raise.return_value = existing_npc
        self.npc_repo.get_by_slug.return_value = None
        expected = build_npc_read_dto(slug="new-slug", name="New NPC")
        self.npc_repo.save.return_value = expected

        data = NPCUpdateDTO(
            slug="new-slug",
            name="New NPC",
            map_id=uuid.uuid4(),
            x=0,
            y=0,
        )
        with patch(_PATCH_NPC, return_value=self.npc_repo):
            result = await services.update_npc(self.session, existing_npc.id, data)

        assert result.slug == "new-slug"
        self.npc_repo.save.assert_awaited_once()

    # ── Delete (additional) ──────────────────────────────

    async def test_delete_npc_success(self) -> None:
        npc = _make_npc()
        self.npc_repo.get_by_id_or_raise.return_value = npc

        with patch(_PATCH_NPC, return_value=self.npc_repo):
            await services.delete_npc(self.session, npc.id)

        self.npc_repo.delete.assert_awaited_once_with(npc)

    # ── Dialogue Upsert (additional) ─────────────────────

    async def test_upsert_dialogue_success(self) -> None:
        npc_id = uuid.uuid4()
        self.npc_repo.get_by_id_or_raise.return_value = NPC(id=npc_id)

        saved_node = AsyncMock()
        saved_node.id = uuid.uuid4()
        self.node_repo.save.return_value = saved_node
        self.node_repo.get_nodes_for_npc.return_value = []

        tree = DialogueTreeCreateDTO(
            nodes=[
                DialogueNodeInputDTO(
                    node_key="root",
                    text="Hi",
                    is_root=True,
                    choices=[
                        DialogueChoiceInputDTO(to_node_key=None, label="Bye"),
                    ],
                ),
            ],
        )

        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            patch(_PATCH_CHOICE, return_value=self.choice_repo),
        ):
            await services.upsert_dialogue_tree(self.session, npc_id, tree)

        self.node_repo.delete_all_for_npc.assert_awaited_once_with(npc_id)
        self.node_repo.save.assert_awaited_once()
        self.choice_repo.save.assert_awaited_once()

    # ── Condition Evaluation ─────────────────────────────

    @pytest.mark.parametrize(
        ("condition", "time_period", "player_level", "expected"),
        [
            (None, None, None, True),
            ({"time_period": "night"}, TimePeriod.NIGHT, None, True),
            ({"time_period": "night"}, TimePeriod.DAY, None, False),
            ({"time_period": "night"}, None, None, False),
            ({"min_level": 5}, None, 10, True),
            ({"min_level": 5}, None, 5, True),
            ({"min_level": 10}, None, 5, False),
            ({"min_level": 10}, None, None, False),
            ({"quest_id": "abc", "quest_status": "in_progress"}, None, None, False),
        ],
        ids=[
            "unconditional",
            "time_match",
            "time_mismatch",
            "time_none",
            "level_above",
            "level_exact",
            "level_below",
            "level_none",
            "quest_skipped",
        ],
    )
    def test_evaluate_condition(
        self,
        condition: dict[str, object] | None,
        time_period: TimePeriod | None,
        player_level: int | None,
        expected: bool,
    ) -> None:
        assert services._evaluate_condition(condition, time_period, player_level) is expected

    # ── Root Selection ───────────────────────────────────

    async def test_get_dialogue_root_conditional_match(self) -> None:
        npc_id = uuid.uuid4()
        npc = _make_npc(id=npc_id)
        self.npc_repo.get_by_id_or_raise.return_value = npc

        node = DialogueNode(
            id=uuid.uuid4(),
            npc_id=npc_id,
            node_key="night-greeting",
            text="Dark night...",
            is_root=True,
            condition={"time_period": "night"},
            sort_order=0,
        )
        node.choices = []

        fallback = DialogueNode(
            id=uuid.uuid4(),
            npc_id=npc_id,
            node_key="default",
            text="Hello!",
            is_root=True,
            condition=None,
            sort_order=1,
        )
        fallback.choices = []

        self.node_repo.get_root_nodes_for_npc.return_value = [node, fallback]
        self.node_repo.get_nodes_for_npc.return_value = [node, fallback]

        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            patch(_PATCH_CHOICE, return_value=self.choice_repo),
        ):
            result = await services.get_dialogue_root(
                self.session,
                npc_id,
                time_period=TimePeriod.NIGHT,
            )

        assert result.node_key == "night-greeting"

    async def test_get_dialogue_root_fallback_unconditional(self) -> None:
        npc_id = uuid.uuid4()
        npc = _make_npc(id=npc_id)
        self.npc_repo.get_by_id_or_raise.return_value = npc

        conditional = DialogueNode(
            id=uuid.uuid4(),
            npc_id=npc_id,
            node_key="night-greeting",
            text="Dark night...",
            is_root=True,
            condition={"time_period": "night"},
            sort_order=0,
        )
        conditional.choices = []

        fallback = DialogueNode(
            id=uuid.uuid4(),
            npc_id=npc_id,
            node_key="default",
            text="Hello!",
            is_root=True,
            condition=None,
            sort_order=1,
        )
        fallback.choices = []

        self.node_repo.get_root_nodes_for_npc.return_value = [conditional, fallback]
        self.node_repo.get_nodes_for_npc.return_value = [conditional, fallback]

        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            patch(_PATCH_CHOICE, return_value=self.choice_repo),
        ):
            result = await services.get_dialogue_root(
                self.session,
                npc_id,
                time_period=TimePeriod.DAY,
            )

        assert result.node_key == "default"

    async def test_get_dialogue_root_inactive_npc(self) -> None:
        npc = _make_npc(is_active=False)
        self.npc_repo.get_by_id_or_raise.return_value = npc

        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_dialogue_root(self.session, npc.id)

    async def test_get_dialogue_root_no_dialogue(self) -> None:
        npc = _make_npc()
        self.npc_repo.get_by_id_or_raise.return_value = npc
        self.node_repo.get_root_nodes_for_npc.return_value = []

        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            pytest.raises(NotFoundError, match="no dialogue"),
        ):
            await services.get_dialogue_root(self.session, npc.id)

    # ── Choose Dialogue ──────────────────────────────────

    async def test_choose_dialogue_not_found(self) -> None:
        npc = _make_npc()
        self.npc_repo.get_by_id_or_raise.return_value = npc
        self.node_repo.get_by_npc_and_key.return_value = None

        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            pytest.raises(NotFoundError, match="node"),
        ):
            await services.choose_dialogue(self.session, npc.id, "nonexistent")

    async def test_get_dialogue_root_no_match_no_fallback(self) -> None:
        npc_id = uuid.uuid4()
        npc = _make_npc(id=npc_id)
        self.npc_repo.get_by_id_or_raise.return_value = npc

        conditional = DialogueNode(
            id=uuid.uuid4(),
            npc_id=npc_id,
            node_key="night-greeting",
            text="Dark night...",
            is_root=True,
            condition={"time_period": "night"},
            sort_order=0,
        )
        conditional.choices = []

        self.node_repo.get_root_nodes_for_npc.return_value = [conditional]
        self.node_repo.get_nodes_for_npc.return_value = [conditional]

        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            patch(_PATCH_CHOICE, return_value=self.choice_repo),
            pytest.raises(NotFoundError, match="No matching"),
        ):
            await services.get_dialogue_root(
                self.session,
                npc_id,
                time_period=TimePeriod.DAY,
            )

    async def test_choose_dialogue_inactive_npc(self) -> None:
        npc = _make_npc(is_active=False)
        self.npc_repo.get_by_id_or_raise.return_value = npc

        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            pytest.raises(NotFoundError),
        ):
            await services.choose_dialogue(self.session, npc.id, "greeting")

    async def test_choose_dialogue_valid(self) -> None:
        npc_id = uuid.uuid4()
        npc = _make_npc(id=npc_id)
        self.npc_repo.get_by_id_or_raise.return_value = npc

        node = DialogueNode(
            id=uuid.uuid4(),
            npc_id=npc_id,
            node_key="heal",
            text="Your team is healed!",
            is_root=False,
        )
        node.choices = [
            DialogueChoice(
                id=uuid.uuid4(),
                from_node_id=node.id,
                to_node_id=None,
                label="Thanks!",
                sort_order=0,
            ),
        ]

        self.node_repo.get_by_npc_and_key.return_value = node
        self.node_repo.get_nodes_for_npc.return_value = [node]

        with (
            patch(_PATCH_NPC, return_value=self.npc_repo),
            patch(_PATCH_NODE, return_value=self.node_repo),
            patch(_PATCH_CHOICE, return_value=self.choice_repo),
        ):
            result = await services.choose_dialogue(self.session, npc_id, "heal")

        assert result.node_key == "heal"
        assert len(result.choices) == 1
        assert result.choices[0].label == "Thanks!"
        assert result.choices[0].to_node_key is None
