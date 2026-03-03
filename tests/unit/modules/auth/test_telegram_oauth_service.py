import base64
import hashlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import AuthenticationError
from src.modules.auth.services.telegram_oauth_service import TelegramOAuthProfile, TelegramOAuthService


def _make_service(**overrides: object) -> TelegramOAuthService:
    defaults = {
        "bot_id": "123456",
        "client_secret": "test-secret",
        "redirect_uri": "http://localhost:8000/v1/auth/telegram/callback",
        "scopes": "openid",
    }
    return TelegramOAuthService(**{**defaults, **overrides})  # type: ignore[arg-type]


class TestGeneratePKCE:
    def test_returns_verifier_and_challenge(self) -> None:
        verifier, challenge = TelegramOAuthService.generate_pkce()

        assert isinstance(verifier, str)
        assert isinstance(challenge, str)
        assert len(verifier) > 40

    def test_s256_correctness(self) -> None:
        verifier, challenge = TelegramOAuthService.generate_pkce()

        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        assert challenge == expected

    def test_uniqueness(self) -> None:
        v1, _ = TelegramOAuthService.generate_pkce()
        v2, _ = TelegramOAuthService.generate_pkce()
        assert v1 != v2


class TestGenerateState:
    def test_returns_string(self) -> None:
        state = TelegramOAuthService.generate_state()
        assert isinstance(state, str)
        assert len(state) > 20

    def test_uniqueness(self) -> None:
        s1 = TelegramOAuthService.generate_state()
        s2 = TelegramOAuthService.generate_state()
        assert s1 != s2


class TestBuildAuthorizationURL:
    def test_contains_all_params(self) -> None:
        service = _make_service()
        url = service.build_authorization_url(state="test-state", code_challenge="test-challenge")

        assert "https://oauth.telegram.org/auth?" in url
        assert "client_id=123456" in url
        assert "redirect_uri=" in url
        assert "scope=openid" in url
        assert "response_type=code" in url
        assert "state=test-state" in url
        assert "code_challenge=test-challenge" in url
        assert "code_challenge_method=S256" in url


class TestExchangeCode:
    async def test_success(self) -> None:
        service = _make_service()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id_token": "test-jwt", "access_token": "at"}

        with patch("src.modules.auth.services.telegram_oauth_service.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await service.exchange_code("test-code", "test-verifier")

        assert result["id_token"] == "test-jwt"
        call_kwargs = mock_client.post.call_args
        assert "Authorization" in call_kwargs.kwargs["headers"]
        assert call_kwargs.kwargs["headers"]["Authorization"].startswith("Basic ")

    async def test_failure_raises_auth_error(self) -> None:
        service = _make_service()
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = "Bad request"
        mock_response.json.return_value = {"error": "invalid_grant", "error_description": "Code expired"}

        with patch("src.modules.auth.services.telegram_oauth_service.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

            with pytest.raises(AuthenticationError, match="Code expired"):
                await service.exchange_code("bad-code", "test-verifier")


class TestValidateIdToken:
    def test_invalid_token_raises_auth_error(self) -> None:
        service = _make_service()

        with pytest.raises(AuthenticationError, match="Invalid Telegram id_token"):
            service.validate_id_token("not-a-valid-jwt")

    def test_returns_profile(self) -> None:
        """validate_id_token should return TelegramOAuthProfile (tested via mock)."""

        service = _make_service()
        fake_payload = {
            "sub": "9999",
            "id": "731708341",
            "preferred_username": "ruslan",
            "name": "Ruslan Korneev",
            "picture": "https://example.com/photo.jpg",
            "aud": "123456",
            "iss": "https://oauth.telegram.org",
        }

        with (
            patch.object(service._jwks_client, "get_signing_key_from_jwt") as mock_jwks,
            patch("src.modules.auth.services.telegram_oauth_service.jwt.decode", return_value=fake_payload),
        ):
            mock_jwks.return_value = MagicMock(key="fake-key")
            result = service.validate_id_token("fake-jwt")

        assert isinstance(result, TelegramOAuthProfile)
        assert result.telegram_id == 731708341
        assert result.username == "ruslan"
        assert result.display_name == "Ruslan Korneev"
        assert result.avatar_url == "https://example.com/photo.jpg"
