import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from src.modules.auth.dto import (
    BanRequestDTO,
    PermissionReadDTO,
    RoleAssignDTO,
    RoleReadDTO,
    TelegramAuthRequest,
    TokenResponse,
    TonProofPayload,
    TonProofRequest,
    UserCreateDTO,
    UserReadDTO,
)
from src.modules.auth.models import Permission, Role, User


class TestTonProofPayload:
    def test_valid_payload(self) -> None:
        payload = TonProofPayload(
            domain="example.com",
            timestamp=1700000000,
            payload="test-payload",
            signature="dGVzdA==",
        )
        assert payload.domain == "example.com"
        assert payload.timestamp == 1700000000
        assert payload.payload == "test-payload"
        assert payload.signature == "dGVzdA=="
        assert payload.state_init is None

    def test_with_state_init(self) -> None:
        payload = TonProofPayload(
            domain="example.com",
            timestamp=1700000000,
            payload="test-payload",
            signature="dGVzdA==",
            state_init="te6cckEAAA==",
        )
        assert payload.state_init == "te6cckEAAA=="

    def test_missing_required_fields(self) -> None:
        with pytest.raises(ValidationError):
            TonProofPayload()  # type: ignore[call-arg]

    def test_domain_max_length(self) -> None:
        with pytest.raises(ValidationError, match="domain"):
            TonProofPayload(
                domain="a" * 254,
                timestamp=1700000000,
                payload="test",
                signature="dGVzdA==",
            )

    def test_signature_invalid_base64_rejected(self) -> None:
        with pytest.raises(ValidationError, match="signature"):
            TonProofPayload(
                domain="example.com",
                timestamp=1700000000,
                payload="test",
                signature="not a valid base64!!!",
            )


class TestTonProofRequest:
    def test_valid_request(self) -> None:
        req = TonProofRequest(
            address="0:abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
            proof=TonProofPayload(
                domain="example.com",
                timestamp=1700000000,
                payload="test-payload",
                signature="dGVzdA==",
            ),
        )
        assert req.address.startswith("0:")
        assert req.proof.domain == "example.com"

    def test_missing_proof(self) -> None:
        with pytest.raises(ValidationError):
            TonProofRequest(address="0:abc")  # type: ignore[call-arg]

    def test_invalid_address_format_rejected(self) -> None:
        proof = TonProofPayload(
            domain="example.com",
            timestamp=1700000000,
            payload="test",
            signature="dGVzdA==",
        )
        with pytest.raises(ValidationError, match="address"):
            TonProofRequest(address="invalid-address", proof=proof)

    def test_valid_address_accepted(self) -> None:
        proof = TonProofPayload(
            domain="example.com",
            timestamp=1700000000,
            payload="test",
            signature="dGVzdA==",
        )
        req = TonProofRequest(
            address="0:abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
            proof=proof,
        )
        assert req.address.startswith("0:")


class TestTelegramAuthRequest:
    def test_all_fields(self) -> None:
        req = TelegramAuthRequest(
            id=123456789,
            first_name="John",
            last_name="Doe",
            username="johndoe",
            photo_url="https://t.me/photo.jpg",
            auth_date=1700000000,
            hash="abcdef1234567890",
        )
        assert req.id == 123456789
        assert req.first_name == "John"
        assert req.last_name == "Doe"
        assert req.username == "johndoe"
        assert req.photo_url == "https://t.me/photo.jpg"
        assert req.auth_date == 1700000000
        assert req.hash == "abcdef1234567890"

    def test_auth_date_zero_rejected(self) -> None:
        with pytest.raises(ValidationError, match="auth_date"):
            TelegramAuthRequest(
                id=123456789,
                first_name="John",
                auth_date=0,
                hash="abcdef1234567890",
            )

    def test_auth_date_negative_rejected(self) -> None:
        with pytest.raises(ValidationError, match="auth_date"):
            TelegramAuthRequest(
                id=123456789,
                first_name="John",
                auth_date=-1,
                hash="abcdef1234567890",
            )

    def test_optional_fields_default_none(self) -> None:
        req = TelegramAuthRequest(
            id=123456789,
            first_name="John",
            auth_date=1700000000,
            hash="abcdef1234567890",
        )
        assert req.last_name is None
        assert req.username is None
        assert req.photo_url is None


class TestTokenResponse:
    def test_default_token_type(self) -> None:
        resp = TokenResponse(access_token="jwt.token.here")
        assert resp.token_type == "bearer"

    def test_custom_token_type(self) -> None:
        resp = TokenResponse(access_token="jwt.token.here", token_type="custom")
        assert resp.token_type == "custom"


class TestUserCreateDTO:
    def test_with_public_key(self) -> None:
        dto = UserCreateDTO(public_key="a" * 64)
        assert dto.public_key == "a" * 64
        assert dto.telegram_id is None

    def test_with_telegram_id(self) -> None:
        dto = UserCreateDTO(telegram_id=123456789)
        assert dto.telegram_id == 123456789
        assert dto.public_key is None

    def test_with_both(self) -> None:
        dto = UserCreateDTO(public_key="a" * 64, telegram_id=123456789)
        assert dto.public_key == "a" * 64
        assert dto.telegram_id == 123456789

    def test_no_auth_method_raises(self) -> None:
        with pytest.raises(ValidationError, match="At least one"):
            UserCreateDTO()


class TestUserReadDTO:
    def test_from_dict(self) -> None:
        user_id = uuid.uuid4()
        now = datetime.now(tz=UTC)
        dto = UserReadDTO(
            id=user_id,
            public_key="a" * 64,
            telegram_id=None,
            wallet_addresses=["addr1"],
            username="player1",
            display_name=None,
            avatar_url=None,
            is_banned=False,
            banned_until=None,
            ban_reason=None,
            created_at=now,
            updated_at=now,
            roles=["admin", "player"],
            permissions=["users.ban", "users.list"],
        )
        assert dto.id == user_id
        assert dto.roles == ["admin", "player"]
        assert dto.permissions == ["users.ban", "users.list"]
        assert dto.created_at == now
        assert dto.updated_at == now

    def test_roles_permissions_as_validation_alias(self) -> None:
        user_id = uuid.uuid4()
        now = datetime.now(tz=UTC)
        dto = UserReadDTO.model_validate(
            {
                "id": user_id,
                "public_key": None,
                "telegram_id": None,
                "wallet_addresses": [],
                "username": None,
                "display_name": None,
                "avatar_url": None,
                "is_banned": False,
                "banned_until": None,
                "ban_reason": None,
                "created_at": now,
                "updated_at": now,
                "role_slugs": ["player"],
                "permission_slugs": ["users.list"],
            }
        )
        assert dto.roles == ["player"]
        assert dto.permissions == ["users.list"]

    def test_model_validate_from_orm(self) -> None:
        perm = Permission(slug="users.ban", name="Ban Users")
        role = Role(slug="admin", name="Administrator")
        role.permissions = [perm]
        now = datetime.now(tz=UTC)
        user = User(
            id=uuid.uuid4(),
            public_key="a" * 64,
            telegram_id=None,
            wallet_addresses=["addr1"],
            username="player1",
            is_banned=False,
            banned_until=None,
            ban_reason=None,
            created_at=now,
            updated_at=now,
        )
        user.roles = [role]

        dto = UserReadDTO.model_validate(user)

        assert dto.roles == ["admin"]
        assert dto.permissions == ["users.ban"]
        assert dto.created_at == now
        assert dto.updated_at == now


class TestBanRequestDTO:
    def test_permanent_ban(self) -> None:
        dto = BanRequestDTO(reason="cheating")
        assert dto.reason == "cheating"
        assert dto.duration_hours is None

    def test_temporary_ban(self) -> None:
        dto = BanRequestDTO(reason="spam", duration_hours=24)
        assert dto.duration_hours == 24

    def test_duration_hours_zero_rejected(self) -> None:
        with pytest.raises(ValidationError, match="duration_hours"):
            BanRequestDTO(reason="spam", duration_hours=0)

    def test_duration_hours_negative_rejected(self) -> None:
        with pytest.raises(ValidationError, match="duration_hours"):
            BanRequestDTO(reason="spam", duration_hours=-5)

    def test_missing_reason_raises(self) -> None:
        with pytest.raises(ValidationError):
            BanRequestDTO()  # type: ignore[call-arg]


class TestRoleAssignDTO:
    def test_valid(self) -> None:
        dto = RoleAssignDTO(role_slug="moderator")
        assert dto.role_slug == "moderator"


class TestRoleReadDTO:
    def test_from_dict(self) -> None:
        role_id = uuid.uuid4()
        dto = RoleReadDTO(
            id=role_id,
            slug="admin",
            name="Administrator",
            description="Full access",
            permissions=["users.ban", "users.list"],
        )
        assert dto.slug == "admin"
        assert dto.permissions == ["users.ban", "users.list"]

    def test_permissions_via_validation_alias(self) -> None:
        role_id = uuid.uuid4()
        dto = RoleReadDTO.model_validate(
            {
                "id": role_id,
                "slug": "admin",
                "name": "Administrator",
                "description": None,
                "permission_slugs": ["users.ban"],
            }
        )
        assert dto.permissions == ["users.ban"]


class TestPermissionReadDTO:
    def test_from_dict(self) -> None:
        perm_id = uuid.uuid4()
        dto = PermissionReadDTO(
            id=perm_id,
            slug="users.ban",
            name="Ban Users",
            description="Can ban users",
        )
        assert dto.slug == "users.ban"
        assert dto.name == "Ban Users"
