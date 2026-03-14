import base64
import hashlib
import hmac
import json
import re
import struct
import time
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlencode

import pytest
from freezegun import freeze_time
from nacl.signing import SigningKey

from src.core.exceptions import AuthenticationError, ConflictError, ForbiddenError, NotFoundError
from src.modules.auth.dto import TelegramAuthRequest, TonProofPayload, TonProofRequest
from src.modules.auth.models import Permission, Role, User, UserRole
from src.modules.auth.services import ban_service, rbac_service
from src.modules.auth.services.auth_service import AuthService
from src.modules.auth.services.jwt_service import JWTService
from src.modules.auth.services.telegram_auth_service import TelegramAuthService
from src.modules.auth.services.telegram_mini_app_service import TelegramMiniAppService
from src.modules.auth.services.telegram_oauth_service import TelegramOAuthProfile
from src.modules.auth.services.ton_proof_service import TonProofService

_JWT_DEFAULTS = {
    "secret": "test-secret-key-that-is-32-bytes",
    "algorithm": "HS256",
    "access_token_ttl_minutes": 30,
    "refresh_token_ttl_days": 7,
    "cookie_secure": False,
    "cookie_samesite": "lax",
}


def _make_jwt_service(**overrides: object) -> JWTService:
    params = {**_JWT_DEFAULTS, **overrides}
    return JWTService(**params)  # type: ignore[arg-type]


class TestJWTService:
    def setup_method(self) -> None:
        self.service = _make_jwt_service()

    def test_create_access_token(self) -> None:
        user_id = uuid.uuid4()
        permissions = ["users.list", "users.ban"]
        token = self.service.create_access_token(user_id, permissions)

        payload = self.service.validate_token(token, expected_type="access")
        assert payload["sub"] == str(user_id)
        assert payload["permissions"] == permissions
        assert payload["type"] == "access"
        assert "exp" in payload
        assert "iat" in payload

    def test_create_refresh_token(self) -> None:
        user_id = uuid.uuid4()
        token = self.service.create_refresh_token(user_id)

        payload = self.service.validate_token(token, expected_type="refresh")
        assert payload["sub"] == str(user_id)
        assert payload["type"] == "refresh"
        assert "permissions" not in payload

    @freeze_time("2025-01-01 00:00:00")
    def test_validate_token_expired(self) -> None:
        user_id = uuid.uuid4()
        token = self.service.create_access_token(user_id, [])

        with freeze_time("2025-01-02 00:00:00"), pytest.raises(AuthenticationError, match="expired"):
            self.service.validate_token(token)

    def test_validate_token_wrong_type(self) -> None:
        user_id = uuid.uuid4()
        token = self.service.create_refresh_token(user_id)

        with pytest.raises(AuthenticationError, match="Expected access"):
            self.service.validate_token(token, expected_type="access")

    def test_validate_token_tampered(self) -> None:
        user_id = uuid.uuid4()
        token = self.service.create_access_token(user_id, [])
        # Tamper with the token payload
        tampered = token[:-5] + "XXXXX"

        with pytest.raises(AuthenticationError, match="Invalid token"):
            self.service.validate_token(tampered)

    def test_validate_token_wrong_secret(self) -> None:
        user_id = uuid.uuid4()
        token = self.service.create_access_token(user_id, [])

        other_service = _make_jwt_service(secret="different-secret-key-32-bytes!!!")
        with pytest.raises(AuthenticationError, match="Invalid token"):
            other_service.validate_token(token)

    def test_set_auth_cookies(self) -> None:
        response = MagicMock()
        self.service.set_auth_cookies(response, "access_tok", "refresh_tok")

        assert response.set_cookie.call_count == 2
        calls = response.set_cookie.call_args_list
        assert calls[0].kwargs["key"] == "access_token"
        assert calls[0].kwargs["value"] == "access_tok"
        assert calls[0].kwargs["httponly"] is True
        assert calls[1].kwargs["key"] == "refresh_token"
        assert calls[1].kwargs["value"] == "refresh_tok"

    def test_clear_auth_cookies(self) -> None:
        response = MagicMock()
        self.service.clear_auth_cookies(response)

        assert response.delete_cookie.call_count == 2


class TestTelegramAuthService:
    BOT_TOKEN = "123456:ABC-DEF"

    def setup_method(self) -> None:
        self.service = TelegramAuthService(bot_token=self.BOT_TOKEN, auth_ttl_seconds=300)

    def _make_valid_auth_data(self, **overrides: object) -> TelegramAuthRequest:
        auth_date = int(time.time())
        data_fields: dict[str, object] = {
            "id": 123456789,
            "first_name": "John",
            "auth_date": auth_date,
        }
        data_fields.update(overrides)

        # Build data_check_string
        check_items = sorted(f"{k}={v}" for k, v in data_fields.items() if v is not None)
        data_check_string = "\n".join(check_items)

        secret_key = hashlib.sha256(self.BOT_TOKEN.encode()).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

        return TelegramAuthRequest(**data_fields, hash=computed_hash)  # type: ignore[arg-type]

    def test_verify_valid(self) -> None:
        auth_data = self._make_valid_auth_data()
        telegram_id = self.service.verify(auth_data)
        assert telegram_id == 123456789

    def test_verify_expired(self) -> None:
        auth_data = self._make_valid_auth_data(auth_date=int(time.time()) - 600)
        with pytest.raises(AuthenticationError, match="expired"):
            self.service.verify(auth_data)

    def test_verify_invalid_hash(self) -> None:
        auth_data = self._make_valid_auth_data()
        auth_data = auth_data.model_copy(update={"hash": "invalid" * 8})
        with pytest.raises(AuthenticationError, match="Invalid"):
            self.service.verify(auth_data)


class TestTonProofService:
    def setup_method(self) -> None:
        self.service = TonProofService(
            proof_ttl_seconds=300,
            allowed_domains=[],
        )
        self.signing_key = SigningKey.generate()
        self.public_key = self.signing_key.verify_key.encode()

    def _make_proof_request(self, *, expired: bool = False, bad_signature: bool = False) -> TonProofRequest:

        ts = int(time.time()) - (600 if expired else 0)
        domain = "example.com"
        payload_str = "test-payload"
        address = "0:" + "ab" * 32

        # Build proof_item per TON Connect spec
        workchain = 0
        addr_hash = bytes.fromhex("ab" * 32)
        domain_bytes = domain.encode("utf-8")

        proof_item = b"ton-proof-item-v2/"
        proof_item += struct.pack("<i", workchain)
        proof_item += addr_hash
        proof_item += struct.pack("<I", len(domain_bytes))
        proof_item += domain_bytes
        proof_item += struct.pack("<Q", ts)
        proof_item += payload_str.encode("utf-8")

        message_hash = hashlib.sha256(proof_item).digest()
        full_message = b"\xff\xff" + b"ton-connect" + message_hash
        final_hash = hashlib.sha256(full_message).digest()

        if bad_signature:
            other_key = SigningKey.generate()
            signed = other_key.sign(final_hash)
        else:
            signed = self.signing_key.sign(final_hash)

        signature_b64 = base64.b64encode(signed.signature).decode()

        return TonProofRequest(
            address=address,
            proof=TonProofPayload(
                domain=domain,
                timestamp=ts,
                payload=payload_str,
                signature=signature_b64,
            ),
        )

    def test_verify_valid_signature_with_known_key(self) -> None:
        request = self._make_proof_request()

        result = self.service.verify(request, known_public_key=self.public_key.hex())

        assert result == self.public_key.hex()

    def test_verify_expired(self) -> None:
        request = self._make_proof_request(expired=True)

        with pytest.raises(AuthenticationError, match="expired"):
            self.service.verify(request, known_public_key=self.public_key.hex())

    def test_verify_invalid_signature(self) -> None:
        request = self._make_proof_request(bad_signature=True)

        with pytest.raises(AuthenticationError, match=r"Invalid.*signature"):
            self.service.verify(request, known_public_key=self.public_key.hex())

    def test_verify_invalid_address_format(self) -> None:
        request = self._make_proof_request()
        request = request.model_copy(update={"address": "invalid-address"})

        with pytest.raises(AuthenticationError, match="Invalid TON address"):
            self.service.verify(request, known_public_key=self.public_key.hex())

    def test_extract_public_key_no_state_init(self) -> None:
        request = TonProofRequest(
            address="0:" + "ab" * 32,
            proof=TonProofPayload(
                domain="example.com",
                timestamp=int(time.time()),
                payload="test",
                signature="dGVzdA==",
                state_init=None,
            ),
        )

        with pytest.raises(AuthenticationError, match="state_init is required"):
            self.service._extract_public_key(request)

    def test_parse_public_key_from_state_init_not_implemented(self) -> None:
        with pytest.raises(NotImplementedError, match="BoC parsing is not implemented"):
            self.service._parse_public_key_from_state_init(b"\x00" * 64)

    def test_verify_without_known_key_raises_not_implemented(self) -> None:
        """Without known_public_key, verify() tries state_init parsing which is not implemented."""

        request = self._make_proof_request()
        # Add a state_init so _extract_public_key proceeds to BoC parsing
        request = request.model_copy(
            update={"proof": request.proof.model_copy(update={"state_init": base64.b64encode(b"\x00" * 64).decode()})}
        )

        with pytest.raises(NotImplementedError, match="BoC parsing"):
            self.service.verify(request)

    def test_verify_domain_not_allowed(self) -> None:
        service = TonProofService(
            proof_ttl_seconds=300,
            allowed_domains=["allowed.com"],
        )
        request = self._make_proof_request()

        with pytest.raises(AuthenticationError, match="not allowed"):
            service.verify(request, known_public_key=self.public_key.hex())


class TestRBACService:
    @pytest.fixture
    def mock_session(self) -> AsyncMock:
        return AsyncMock()

    def _make_user(self, *, roles: list[Role] | None = None) -> User:
        user = User(id=uuid.uuid4(), public_key="a" * 64)
        user.roles = roles or []
        return user

    async def test_assign_role(self, mock_session: AsyncMock) -> None:
        user = self._make_user()
        role = Role(id=uuid.uuid4(), slug="player", name="Player")
        role.permissions = []

        user_repo = AsyncMock()
        role_repo = AsyncMock()
        role_repo.get_by_slug.return_value = role
        user_repo.get_by_id_or_raise.return_value = user

        with (
            patch("src.modules.auth.services.rbac_service.RoleRepository", return_value=role_repo),
            patch("src.modules.auth.services.rbac_service.UserRepository", return_value=user_repo),
        ):
            await rbac_service.assign_role(mock_session, user.id, "player")

        mock_session.add.assert_called_once()
        added = mock_session.add.call_args[0][0]
        assert isinstance(added, UserRole)
        assert added.user_id == user.id
        assert added.role_id == role.id
        mock_session.flush.assert_awaited_once()

    async def test_assign_role_idempotent(self, mock_session: AsyncMock) -> None:
        role = Role(id=uuid.uuid4(), slug="player", name="Player")
        role.permissions = []
        user = self._make_user(roles=[role])

        user_repo = AsyncMock()
        role_repo = AsyncMock()
        role_repo.get_by_slug.return_value = role
        user_repo.get_by_id_or_raise.return_value = user

        with (
            patch("src.modules.auth.services.rbac_service.RoleRepository", return_value=role_repo),
            patch("src.modules.auth.services.rbac_service.UserRepository", return_value=user_repo),
        ):
            await rbac_service.assign_role(mock_session, user.id, "player")

        mock_session.add.assert_not_called()

    async def test_revoke_role(self, mock_session: AsyncMock) -> None:
        role = Role(id=uuid.uuid4(), slug="admin", name="Admin")
        role.permissions = []

        role_repo = AsyncMock()
        role_repo.get_by_slug.return_value = role

        execute_result = MagicMock()
        execute_result.rowcount = 1
        mock_session.execute.return_value = execute_result

        user_id = uuid.uuid4()
        with patch("src.modules.auth.services.rbac_service.RoleRepository", return_value=role_repo):
            await rbac_service.revoke_role(mock_session, user_id, "admin")

        mock_session.execute.assert_awaited_once()
        mock_session.flush.assert_awaited_once()

    async def test_revoke_role_not_found(self, mock_session: AsyncMock) -> None:
        role_repo = AsyncMock()
        role_repo.get_by_slug.return_value = None

        with (
            patch("src.modules.auth.services.rbac_service.RoleRepository", return_value=role_repo),
            pytest.raises(NotFoundError, match=r"Role.*not found"),
        ):
            await rbac_service.revoke_role(mock_session, uuid.uuid4(), "nonexistent")

    async def test_revoke_role_not_assigned(self, mock_session: AsyncMock) -> None:
        role = Role(id=uuid.uuid4(), slug="admin", name="Admin")
        role.permissions = []

        role_repo = AsyncMock()
        role_repo.get_by_slug.return_value = role

        execute_result = MagicMock()
        execute_result.rowcount = 0
        mock_session.execute.return_value = execute_result

        with (
            patch("src.modules.auth.services.rbac_service.RoleRepository", return_value=role_repo),
            pytest.raises(NotFoundError, match="does not have role"),
        ):
            await rbac_service.revoke_role(mock_session, uuid.uuid4(), "admin")

    async def test_get_permissions(self, mock_session: AsyncMock) -> None:
        perm1 = Permission(slug="users.list", name="List Users")
        perm2 = Permission(slug="users.ban", name="Ban Users")
        role = Role(slug="admin", name="Administrator")
        role.permissions = [perm1, perm2]
        user = self._make_user(roles=[role])

        user_repo = AsyncMock()
        user_repo.get_by_id_or_raise.return_value = user

        with patch("src.modules.auth.services.rbac_service.UserRepository", return_value=user_repo):
            perms = await rbac_service.get_user_permissions(mock_session, user.id)

        assert perms == ["users.list", "users.ban"]

    async def test_revoke_role_by_id_success(self, mock_session: AsyncMock) -> None:
        """revoke_role_by_id deletes the UserRole row and flushes."""
        user_id = uuid.uuid4()
        role_id = uuid.uuid4()

        execute_result = MagicMock()
        execute_result.rowcount = 1
        mock_session.execute.return_value = execute_result

        await rbac_service.revoke_role_by_id(mock_session, user_id, role_id)

        mock_session.execute.assert_awaited_once()
        mock_session.flush.assert_awaited_once()

    async def test_revoke_role_by_id_not_found(self, mock_session: AsyncMock) -> None:
        """revoke_role_by_id raises NotFoundError when user does not have the role."""
        execute_result = MagicMock()
        execute_result.rowcount = 0
        mock_session.execute.return_value = execute_result

        with pytest.raises(NotFoundError, match="does not have this role"):
            await rbac_service.revoke_role_by_id(mock_session, uuid.uuid4(), uuid.uuid4())


class TestBanService:
    @pytest.fixture
    def mock_session(self) -> AsyncMock:
        return AsyncMock()

    def _make_user(self, *, roles: list[Role] | None = None) -> User:
        user = User(id=uuid.uuid4(), public_key="a" * 64)
        user.roles = roles or []
        return user

    async def test_ban_user(self, mock_session: AsyncMock) -> None:
        user = self._make_user()

        user_repo = AsyncMock()
        user_repo.get_by_id_or_raise.return_value = user

        with patch("src.modules.auth.services.ban_service.UserRepository", return_value=user_repo):
            result = await ban_service.ban_user(mock_session, user.id, "cheating", duration_hours=24)

        assert result.is_banned is True
        assert result.ban_reason == "cheating"
        assert result.banned_until is not None
        mock_session.flush.assert_awaited_once()

    async def test_ban_user_permanent(self, mock_session: AsyncMock) -> None:
        user = self._make_user()

        user_repo = AsyncMock()
        user_repo.get_by_id_or_raise.return_value = user

        with patch("src.modules.auth.services.ban_service.UserRepository", return_value=user_repo):
            result = await ban_service.ban_user(mock_session, user.id, "serious violation")

        assert result.is_banned is True
        assert result.ban_reason == "serious violation"
        assert result.banned_until is None
        mock_session.flush.assert_awaited_once()

    async def test_ban_user_not_found(self, mock_session: AsyncMock) -> None:
        user_repo = AsyncMock()
        user_repo.get_by_id_or_raise.side_effect = NotFoundError("User not found")

        with (
            patch("src.modules.auth.services.ban_service.UserRepository", return_value=user_repo),
            pytest.raises(NotFoundError, match="User not found"),
        ):
            await ban_service.ban_user(mock_session, uuid.uuid4(), "reason")

    async def test_unban_user(self, mock_session: AsyncMock) -> None:
        user = self._make_user()
        user.is_banned = True
        user.ban_reason = "cheating"
        user.banned_until = datetime.now(tz=UTC) + timedelta(hours=24)

        user_repo = AsyncMock()
        user_repo.get_by_id_or_raise.return_value = user

        with patch("src.modules.auth.services.ban_service.UserRepository", return_value=user_repo):
            result = await ban_service.unban_user(mock_session, user.id)

        assert result.is_banned is False
        assert result.ban_reason is None
        assert result.banned_until is None
        mock_session.flush.assert_awaited_once()

    async def test_unban_user_not_found(self, mock_session: AsyncMock) -> None:
        user_repo = AsyncMock()
        user_repo.get_by_id_or_raise.side_effect = NotFoundError("User not found")

        with (
            patch("src.modules.auth.services.ban_service.UserRepository", return_value=user_repo),
            pytest.raises(NotFoundError, match="User not found"),
        ):
            await ban_service.unban_user(mock_session, uuid.uuid4())


def _make_auth_service(mock_session: AsyncMock) -> AuthService:
    user_repo = AsyncMock()
    jwt_service = _make_jwt_service()
    ton_proof_service = TonProofService(proof_ttl_seconds=300, allowed_domains=[])
    telegram_auth_service = TelegramAuthService(bot_token="123456:ABC-DEF", auth_ttl_seconds=300)
    return AuthService(
        session=mock_session,
        user_repo=user_repo,
        jwt_service=jwt_service,
        ton_proof_service=ton_proof_service,
        telegram_auth_service=telegram_auth_service,
    )


class TestAuthService:
    @pytest.fixture
    def mock_session(self) -> AsyncMock:
        session = AsyncMock()
        session.refresh = AsyncMock()
        return session

    @pytest.fixture
    def ton_proof_request(self) -> TonProofRequest:
        return TonProofRequest(
            address="0:" + "ab" * 32,
            proof=TonProofPayload(
                domain="example.com",
                timestamp=int(time.time()),
                payload="test",
                signature="dGVzdA==",
            ),
        )

    def _make_user(
        self,
        *,
        is_banned: bool = False,
        banned_until: datetime | None = None,
        ban_reason: str | None = None,
        roles: list[Role] | None = None,
    ) -> User:
        perm = Permission(slug="play.game", name="Play Game")
        role = Role(slug="player", name="Player")
        role.permissions = [perm]
        user = User(
            id=uuid.uuid4(),
            public_key="a" * 64,
            wallet_addresses=[],
            is_banned=is_banned,
            banned_until=banned_until,
            ban_reason=ban_reason,
        )
        user.roles = roles if roles is not None else [role]
        return user

    async def test_login_ton_creates_user(self, mock_session: AsyncMock, ton_proof_request: TonProofRequest) -> None:
        service = _make_auth_service(mock_session)

        public_key_hex = "ab" * 32
        new_user = self._make_user()
        new_user.public_key = public_key_hex

        service._ton_proof = MagicMock()
        service._ton_proof.verify.return_value = public_key_hex

        # First call: user not found by wallet; second: not found by key; third: after creation
        service._user_repo = AsyncMock()
        service._user_repo.get_by_wallet_address.return_value = None
        service._user_repo.get_by_public_key.return_value = None
        service._user_repo.get_by_id.return_value = new_user

        response = MagicMock()

        with patch(
            "src.modules.auth.services.auth_service.rbac_service.assign_role", new_callable=AsyncMock
        ) as mock_assign:
            result = await service.login_ton(ton_proof_request, response)
            mock_assign.assert_awaited_once()

        assert result.access_token
        assert result.token_type == "bearer"
        mock_session.add.assert_called()
        # verify() should be called without known_public_key (new user)
        service._ton_proof.verify.assert_called_once_with(ton_proof_request, known_public_key=None)

    async def test_login_ton_returning_user(self, mock_session: AsyncMock, ton_proof_request: TonProofRequest) -> None:
        service = _make_auth_service(mock_session)

        public_key_hex = "ab" * 32
        existing_user = self._make_user()
        existing_user.public_key = public_key_hex
        existing_user.wallet_addresses = ["0:" + "ab" * 32]

        service._ton_proof = MagicMock()
        service._ton_proof.verify.return_value = public_key_hex

        service._user_repo = AsyncMock()
        service._user_repo.get_by_wallet_address.return_value = existing_user

        response = MagicMock()

        result = await service.login_ton(ton_proof_request, response)

        assert result.access_token
        # verify() should be called with known_public_key (returning user)
        service._ton_proof.verify.assert_called_once_with(ton_proof_request, known_public_key=public_key_hex)

    async def test_login_banned_user(self, mock_session: AsyncMock, ton_proof_request: TonProofRequest) -> None:
        service = _make_auth_service(mock_session)

        banned_user = self._make_user(is_banned=True, ban_reason="cheating")
        banned_user.public_key = "ab" * 32

        service._ton_proof = MagicMock()
        service._ton_proof.verify.return_value = "ab" * 32

        service._user_repo = AsyncMock()
        service._user_repo.get_by_wallet_address.return_value = None
        service._user_repo.get_by_public_key.return_value = banned_user

        response = MagicMock()

        with pytest.raises(ForbiddenError, match="banned"):
            await service.login_ton(ton_proof_request, response)

    async def test_login_temp_ban_expired(self, mock_session: AsyncMock, ton_proof_request: TonProofRequest) -> None:
        service = _make_auth_service(mock_session)

        expired_ban_user = self._make_user(
            is_banned=True,
            banned_until=datetime.now(tz=UTC) - timedelta(hours=1),
            ban_reason="spam",
        )
        expired_ban_user.public_key = "ab" * 32

        service._ton_proof = MagicMock()
        service._ton_proof.verify.return_value = "ab" * 32

        service._user_repo = AsyncMock()
        service._user_repo.get_by_wallet_address.return_value = None
        service._user_repo.get_by_public_key.return_value = expired_ban_user

        response = MagicMock()

        result = await service.login_ton(ton_proof_request, response)

        assert result.access_token
        # Ban should be auto-cleared
        assert expired_ban_user.is_banned is False
        assert expired_ban_user.banned_until is None
        assert expired_ban_user.ban_reason is None
        # flush() should be called for ban status change
        mock_session.flush.assert_awaited()

    async def test_login_telegram_creates_user(self, mock_session: AsyncMock) -> None:
        service = _make_auth_service(mock_session)

        new_user = self._make_user()
        new_user.telegram_id = 123456789

        service._telegram_auth = MagicMock()
        service._telegram_auth.verify.return_value = 123456789

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = None
        service._user_repo.get_by_id.return_value = new_user

        response = MagicMock()

        bot_token = "123456:ABC-DEF"
        auth_date = int(time.time())
        data_fields = {"first_name": "John", "id": 123456789, "auth_date": auth_date}
        check_items = sorted(f"{k}={v}" for k, v in data_fields.items())
        data_check_string = "\n".join(check_items)
        secret_key = hashlib.sha256(bot_token.encode()).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

        auth_data = TelegramAuthRequest(
            id=123456789,
            first_name="John",
            auth_date=auth_date,
            hash=computed_hash,
        )

        with patch(
            "src.modules.auth.services.auth_service.rbac_service.assign_role", new_callable=AsyncMock
        ) as mock_assign:
            result = await service.login_telegram(auth_data, response)
            mock_assign.assert_awaited_once()

        assert result.access_token
        assert result.token_type == "bearer"
        mock_session.add.assert_called()

    async def test_login_telegram_profile_creates_user(self, mock_session: AsyncMock) -> None:

        service = _make_auth_service(mock_session)

        new_user = self._make_user()
        new_user.telegram_id = 999888777

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = None
        service._user_repo.get_by_id.return_value = new_user

        response = MagicMock()
        profile = TelegramOAuthProfile(telegram_id=999888777, username="testuser", display_name="Test User")

        with patch(
            "src.modules.auth.services.auth_service.rbac_service.assign_role", new_callable=AsyncMock
        ) as mock_assign:
            result = await service.login_telegram_profile(profile, response)
            mock_assign.assert_awaited_once()

        assert result.access_token
        assert result.token_type == "bearer"
        mock_session.add.assert_called()

    async def test_login_telegram_profile_existing_user(self, mock_session: AsyncMock) -> None:

        service = _make_auth_service(mock_session)

        existing_user = self._make_user()
        existing_user.telegram_id = 999888777

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = existing_user

        response = MagicMock()
        profile = TelegramOAuthProfile(telegram_id=999888777, username="newname", display_name="New Name")
        result = await service.login_telegram_profile(profile, response)

        assert result.access_token
        assert result.token_type == "bearer"
        assert existing_user.username == "newname"
        assert existing_user.display_name == "New Name"

    async def test_login_telegram_existing_user_updates_username(self, mock_session: AsyncMock) -> None:
        service = _make_auth_service(mock_session)

        existing_user = self._make_user()
        existing_user.telegram_id = 123456789
        existing_user.username = "old_name"

        service._telegram_auth = MagicMock()
        service._telegram_auth.verify.return_value = 123456789

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = existing_user

        response = MagicMock()
        auth_data = TelegramAuthRequest(
            id=123456789,
            first_name="John",
            username="new_name",
            auth_date=int(time.time()),
            hash="dummy",
        )

        result = await service.login_telegram(auth_data, response)

        assert result.access_token
        assert existing_user.username == "new_name"

    async def test_logout(self, mock_session: AsyncMock) -> None:
        service = _make_auth_service(mock_session)
        response = MagicMock()

        service.logout(response)

        assert response.delete_cookie.call_count == 2

    async def test_refresh(self, mock_session: AsyncMock) -> None:
        service = _make_auth_service(mock_session)
        user = self._make_user()

        # Create a valid refresh token
        refresh_token = service._jwt.create_refresh_token(user.id)

        service._user_repo = AsyncMock()
        service._user_repo.get_by_id.return_value = user

        response = MagicMock()
        result = await service.refresh(refresh_token, response)

        assert result.access_token
        assert result.token_type == "bearer"

    async def test_refresh_user_not_found(self, mock_session: AsyncMock) -> None:
        service = _make_auth_service(mock_session)
        user_id = uuid.uuid4()

        refresh_token = service._jwt.create_refresh_token(user_id)

        service._user_repo = AsyncMock()
        service._user_repo.get_by_id.return_value = None

        response = MagicMock()
        with pytest.raises(AuthenticationError, match="User not found"):
            await service.refresh(refresh_token, response)

    async def test_refresh_invalid_sub_raises(self, mock_session: AsyncMock) -> None:
        """Lines 154-155: non-string sub in refresh token raises AuthenticationError."""
        service = _make_auth_service(mock_session)

        # Mock validate_token to return payload with non-string sub
        service._jwt = MagicMock()
        service._jwt.validate_token.return_value = {"sub": 12345, "type": "refresh"}

        response = MagicMock()
        with pytest.raises(AuthenticationError, match="Invalid token payload"):
            await service.refresh("dummy-token", response)

    async def test_login_telegram_conflict_different_telegram_id(self, mock_session: AsyncMock) -> None:
        """Lines 105-106: user already has a different telegram_id linked → ConflictError."""
        service = _make_auth_service(mock_session)

        # existing_user has telegram_id=999 from DB lookup, but current_user has telegram_id=111
        existing_user = self._make_user()
        existing_user.telegram_id = 111222333

        service._telegram_auth = MagicMock()
        service._telegram_auth.verify.return_value = 111222333

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = existing_user

        response = MagicMock()
        auth_data = TelegramAuthRequest(id=111222333, first_name="John", auth_date=int(time.time()), hash="dummy")

        # Simulate linking: current_user already has a *different* telegram_id
        current_user = self._make_user()
        current_user.telegram_id = 999888777  # different from 111222333

        # Since existing_user != current_user, resolve_user_for_linking raises ConflictError
        with pytest.raises(ConflictError, match="already linked to another account"):
            await service.login_telegram(auth_data, response, current_user=current_user)

    async def test_login_telegram_user_has_different_telegram_id_raises(self, mock_session: AsyncMock) -> None:
        """Lines 104-106: user.telegram_id != telegram_id from verify → ConflictError."""
        service = _make_auth_service(mock_session)

        # User already has a different telegram_id linked
        existing_user = self._make_user()
        existing_user.telegram_id = 444555666  # different from what verify returns

        service._telegram_auth = MagicMock()
        service._telegram_auth.verify.return_value = 111222333

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = None  # no user by this telegram_id

        response = MagicMock()
        auth_data = TelegramAuthRequest(id=111222333, first_name="John", auth_date=int(time.time()), hash="dummy")

        # current_user already has telegram_id=444555666, linking tries to set 111222333
        with pytest.raises(ConflictError, match="different telegram_id"):
            await service.login_telegram(auth_data, response, current_user=existing_user)

    async def test_login_telegram_profile_conflict_different_telegram_id(self, mock_session: AsyncMock) -> None:
        """Lines 130-131: login_telegram_profile with already different telegram_id → ConflictError."""
        service = _make_auth_service(mock_session)

        existing_user = self._make_user()
        existing_user.telegram_id = 444555666  # different from profile

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = None  # no user by profile's telegram_id

        response = MagicMock()
        profile = TelegramOAuthProfile(telegram_id=999888777, username="testuser", display_name="Test User")

        with pytest.raises(ConflictError, match="different telegram_id"):
            await service.login_telegram_profile(profile, response, current_user=existing_user)

    async def test_login_telegram_profile_updates_avatar(self, mock_session: AsyncMock) -> None:
        """Lines 142-143: avatar_url update in login_telegram_profile."""
        service = _make_auth_service(mock_session)

        existing_user = self._make_user()
        existing_user.telegram_id = 999888777
        existing_user.avatar_url = "https://old-avatar.com/pic.jpg"

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = existing_user

        response = MagicMock()
        profile = TelegramOAuthProfile(
            telegram_id=999888777,
            username="testuser",
            display_name="Test User",
            avatar_url="https://new-avatar.com/pic.jpg",
        )
        result = await service.login_telegram_profile(profile, response)

        assert result.access_token
        assert existing_user.avatar_url == "https://new-avatar.com/pic.jpg"
        mock_session.flush.assert_awaited()


class TestAccountLinking:
    @pytest.fixture
    def mock_session(self) -> AsyncMock:
        session = AsyncMock()
        session.refresh = AsyncMock()
        return session

    @pytest.fixture
    def ton_proof_request(self) -> TonProofRequest:
        return TonProofRequest(
            address="0:" + "ab" * 32,
            proof=TonProofPayload(
                domain="example.com",
                timestamp=int(time.time()),
                payload="test",
                signature="dGVzdA==",
            ),
        )

    def _make_user(
        self,
        *,
        public_key: str | None = "a" * 64,
        telegram_id: int | None = None,
        wallet_addresses: list[str] | None = None,
    ) -> User:
        perm = Permission(slug="play.game", name="Play Game")
        role = Role(slug="player", name="Player")
        role.permissions = [perm]
        user = User(
            id=uuid.uuid4(),
            public_key=public_key,
            telegram_id=telegram_id,
            wallet_addresses=wallet_addresses or [],
        )
        user.roles = [role]
        return user

    async def test_link_telegram_to_ton_user(self, mock_session: AsyncMock) -> None:
        """User logged in via TON, now links Telegram identity."""
        service = _make_auth_service(mock_session)

        current_user = self._make_user(public_key="a" * 64, telegram_id=None)

        service._telegram_auth = MagicMock()
        service._telegram_auth.verify.return_value = 111222333

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = None

        response = MagicMock()
        auth_data = TelegramAuthRequest(id=111222333, first_name="John", auth_date=int(time.time()), hash="dummy")

        result = await service.login_telegram(auth_data, response, current_user=current_user)

        assert result.access_token
        assert current_user.telegram_id == 111222333

    async def test_link_ton_to_telegram_user(self, mock_session: AsyncMock, ton_proof_request: TonProofRequest) -> None:
        """User logged in via Telegram, now links TON identity."""
        service = _make_auth_service(mock_session)
        public_key_hex = "ab" * 32

        current_user = self._make_user(public_key=None, telegram_id=999888)

        service._ton_proof = MagicMock()
        service._ton_proof.verify.return_value = public_key_hex

        service._user_repo = AsyncMock()
        service._user_repo.get_by_wallet_address.return_value = None
        service._user_repo.get_by_public_key.return_value = None

        response = MagicMock()
        result = await service.login_ton(ton_proof_request, response, current_user=current_user)

        assert result.access_token
        assert current_user.public_key == public_key_hex

    async def test_link_telegram_oauth_to_ton_user(self, mock_session: AsyncMock) -> None:
        """User logged in via TON, now links Telegram via OAuth."""
        service = _make_auth_service(mock_session)

        current_user = self._make_user(public_key="a" * 64, telegram_id=None)

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = None

        response = MagicMock()
        profile = TelegramOAuthProfile(telegram_id=444555666, username="oauthuser")

        result = await service.login_telegram_profile(profile, response, current_user=current_user)

        assert result.access_token
        assert current_user.telegram_id == 444555666

    async def test_link_conflict_identity_belongs_to_other(self, mock_session: AsyncMock) -> None:
        """Telegram identity belongs to a different user → ConflictError."""
        service = _make_auth_service(mock_session)

        current_user = self._make_user(public_key="a" * 64, telegram_id=None)
        other_user = self._make_user(public_key=None, telegram_id=111222333)

        service._telegram_auth = MagicMock()
        service._telegram_auth.verify.return_value = 111222333

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = other_user

        response = MagicMock()
        auth_data = TelegramAuthRequest(id=111222333, first_name="John", auth_date=int(time.time()), hash="dummy")

        with pytest.raises(ConflictError, match="already linked to another account"):
            await service.login_telegram(auth_data, response, current_user=current_user)

    async def test_link_conflict_already_has_different_field(
        self, mock_session: AsyncMock, ton_proof_request: TonProofRequest
    ) -> None:
        """User already has a different public_key → ConflictError."""
        service = _make_auth_service(mock_session)

        current_user = self._make_user(public_key="b" * 64, telegram_id=999888)

        service._ton_proof = MagicMock()
        service._ton_proof.verify.return_value = "ab" * 32  # different from "b" * 64

        service._user_repo = AsyncMock()
        service._user_repo.get_by_wallet_address.return_value = None
        service._user_repo.get_by_public_key.return_value = None

        response = MagicMock()

        with pytest.raises(ConflictError, match="different public_key"):
            await service.login_ton(ton_proof_request, response, current_user=current_user)

    async def test_link_same_identity_is_noop(self, mock_session: AsyncMock) -> None:
        """Re-linking the same telegram_id to the same user is a no-op."""
        service = _make_auth_service(mock_session)

        user = self._make_user(public_key="a" * 64, telegram_id=111222333)

        service._telegram_auth = MagicMock()
        service._telegram_auth.verify.return_value = 111222333

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = user

        response = MagicMock()
        auth_data = TelegramAuthRequest(id=111222333, first_name="John", auth_date=int(time.time()), hash="dummy")

        result = await service.login_telegram(auth_data, response, current_user=user)

        assert result.access_token
        assert user.telegram_id == 111222333

    async def test_link_ton_adds_wallet_address(
        self, mock_session: AsyncMock, ton_proof_request: TonProofRequest
    ) -> None:
        """When linking TON, wallet_address is also added."""
        service = _make_auth_service(mock_session)
        public_key_hex = "ab" * 32

        current_user = self._make_user(public_key=None, telegram_id=999888)

        service._ton_proof = MagicMock()
        service._ton_proof.verify.return_value = public_key_hex

        service._user_repo = AsyncMock()
        service._user_repo.get_by_wallet_address.return_value = None
        service._user_repo.get_by_public_key.return_value = None

        response = MagicMock()
        result = await service.login_ton(ton_proof_request, response, current_user=current_user)

        assert result.access_token
        assert current_user.public_key == public_key_hex
        assert ton_proof_request.address in current_user.wallet_addresses

    async def test_login_without_jwt_unchanged(self, mock_session: AsyncMock) -> None:
        """Without JWT (current_user=None), behavior is unchanged — creates new user."""
        service = _make_auth_service(mock_session)

        new_user = self._make_user(telegram_id=111222333)

        service._telegram_auth = MagicMock()
        service._telegram_auth.verify.return_value = 111222333

        service._user_repo = AsyncMock()
        service._user_repo.get_by_telegram_id.return_value = None
        service._user_repo.get_by_id.return_value = new_user

        response = MagicMock()
        auth_data = TelegramAuthRequest(id=111222333, first_name="John", auth_date=int(time.time()), hash="dummy")

        with patch("src.modules.auth.services.auth_service.rbac_service.assign_role", new_callable=AsyncMock):
            result = await service.login_telegram(auth_data, response, current_user=None)

        assert result.access_token
        mock_session.add.assert_called()


class TestTelegramMiniAppService:
    BOT_TOKEN = "123456:ABC-DEF"

    def setup_method(self) -> None:

        self.service = TelegramMiniAppService(bot_token=self.BOT_TOKEN, auth_ttl_seconds=300)

    def _make_valid_init_data(self, **user_overrides: object) -> str:
        user_data: dict[str, object] = {
            "id": 123456789,
            "first_name": "John",
            "last_name": "Doe",
            "username": "johndoe",
            "photo_url": "https://t.me/i/userpic/photo.jpg",
        }
        user_data.update(user_overrides)

        auth_date = str(int(time.time()))
        params: dict[str, str] = {
            "user": json.dumps(user_data, separators=(",", ":")),
            "auth_date": auth_date,
        }

        # Build data_check_string: sorted key=value pairs joined by \n
        check_items = sorted(f"{k}={v}" for k, v in params.items())
        data_check_string = "\n".join(check_items)

        secret_key = hmac.new(b"WebAppData", self.BOT_TOKEN.encode(), hashlib.sha256).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

        params["hash"] = computed_hash
        return urlencode(params)

    def test_verify_valid(self) -> None:
        init_data = self._make_valid_init_data()
        profile = self.service.verify(init_data)

        assert profile.telegram_id == 123456789
        assert profile.username == "johndoe"
        assert profile.display_name == "John Doe"
        assert profile.avatar_url == "https://t.me/i/userpic/photo.jpg"

    def test_verify_expired(self) -> None:
        init_data = self._make_valid_init_data()
        # Replace auth_date with an expired one — need to rebuild
        user_data = {"id": 123456789, "first_name": "John"}
        auth_date = str(int(time.time()) - 600)
        params: dict[str, str] = {
            "user": json.dumps(user_data, separators=(",", ":")),
            "auth_date": auth_date,
        }
        check_items = sorted(f"{k}={v}" for k, v in params.items())
        data_check_string = "\n".join(check_items)
        secret_key = hmac.new(b"WebAppData", self.BOT_TOKEN.encode(), hashlib.sha256).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        params["hash"] = computed_hash
        init_data = urlencode(params)

        with pytest.raises(AuthenticationError, match="expired"):
            self.service.verify(init_data)

    def test_verify_invalid_hash(self) -> None:
        init_data = self._make_valid_init_data()
        # Replace hash with invalid one

        init_data = re.sub(r"hash=[^&]+", "hash=" + "a" * 64, init_data)

        with pytest.raises(AuthenticationError, match="Invalid"):
            self.service.verify(init_data)

    def test_verify_missing_user(self) -> None:

        auth_date = str(int(time.time()))
        params: dict[str, str] = {"auth_date": auth_date}
        check_items = sorted(f"{k}={v}" for k, v in params.items())
        data_check_string = "\n".join(check_items)
        secret_key = hmac.new(b"WebAppData", self.BOT_TOKEN.encode(), hashlib.sha256).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        params["hash"] = computed_hash
        init_data = urlencode(params)

        with pytest.raises(AuthenticationError, match="Missing user"):
            self.service.verify(init_data)

    def test_verify_missing_hash(self) -> None:

        params = {"auth_date": str(int(time.time())), "user": '{"id":1,"first_name":"A"}'}
        init_data = urlencode(params)

        with pytest.raises(AuthenticationError, match="Missing hash"):
            self.service.verify(init_data)

    def test_verify_display_name_without_last_name(self) -> None:
        init_data = self._make_valid_init_data(first_name="Alice", last_name=None)
        profile = self.service.verify(init_data)

        assert profile.display_name == "Alice"

    def test_verify_invalid_json_user(self) -> None:
        """Invalid JSON in the user field raises AuthenticationError."""
        auth_date = str(int(time.time()))
        params: dict[str, str] = {
            "user": "not-valid-json{{{",
            "auth_date": auth_date,
        }
        check_items = sorted(f"{k}={v}" for k, v in params.items())
        data_check_string = "\n".join(check_items)
        secret_key = hmac.new(b"WebAppData", self.BOT_TOKEN.encode(), hashlib.sha256).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        params["hash"] = computed_hash
        init_data = urlencode(params)

        with pytest.raises(AuthenticationError, match="Invalid user JSON"):
            self.service.verify(init_data)

    def test_verify_missing_id_in_user(self) -> None:
        """User JSON without an 'id' field raises AuthenticationError."""
        init_data = self._make_valid_init_data()
        # Build user data without 'id'
        user_data = {"first_name": "NoId", "username": "noid"}
        auth_date = str(int(time.time()))
        params: dict[str, str] = {
            "user": json.dumps(user_data, separators=(",", ":")),
            "auth_date": auth_date,
        }
        check_items = sorted(f"{k}={v}" for k, v in params.items())
        data_check_string = "\n".join(check_items)
        secret_key = hmac.new(b"WebAppData", self.BOT_TOKEN.encode(), hashlib.sha256).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        params["hash"] = computed_hash
        init_data = urlencode(params)

        with pytest.raises(AuthenticationError, match="Missing 'id'"):
            self.service.verify(init_data)

    def test_verify_success_with_last_name(self) -> None:
        """Display name is 'first last' when last_name is present."""
        init_data = self._make_valid_init_data(first_name="John", last_name="Doe")
        profile = self.service.verify(init_data)

        assert profile.display_name == "John Doe"
        assert profile.telegram_id == 123456789

    def test_verify_missing_auth_date(self) -> None:
        """init_data without auth_date raises AuthenticationError."""
        user_data = {"id": 123456789, "first_name": "John"}
        params: dict[str, str] = {
            "user": json.dumps(user_data, separators=(",", ":")),
        }
        check_items = sorted(f"{k}={v}" for k, v in params.items())
        data_check_string = "\n".join(check_items)
        secret_key = hmac.new(b"WebAppData", self.BOT_TOKEN.encode(), hashlib.sha256).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        params["hash"] = computed_hash
        init_data = urlencode(params)

        with pytest.raises(AuthenticationError, match="Missing auth_date"):
            self.service.verify(init_data)
