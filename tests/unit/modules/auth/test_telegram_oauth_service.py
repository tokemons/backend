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
        "allowed_hosts": ["localhost"],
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
        url = service.build_authorization_url(
            state="test-state", code_challenge="test-challenge", host="localhost:8000"
        )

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

            result = await service.exchange_code("test-code", "test-verifier", "localhost:8000")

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
                await service.exchange_code("bad-code", "test-verifier", "localhost:8000")

    async def test_malformed_response_error_parsing(self) -> None:
        """When response body is not valid JSON, _extract_error_detail falls back to resp.text."""
        service = _make_service()
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"
        mock_response.json.side_effect = ValueError("No JSON")

        with patch("src.modules.auth.services.telegram_oauth_service.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

            with pytest.raises(AuthenticationError, match="Internal Server Error"):
                await service.exchange_code("code", "verifier", "localhost:8000")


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

    def test_missing_id_claim_raises_auth_error(self) -> None:
        """validate_id_token raises when 'id' claim is absent from payload."""
        service = _make_service()
        fake_payload = {
            "sub": "9999",
            "preferred_username": "ruslan",
            "name": "Ruslan Korneev",
            "aud": "123456",
        }

        with (
            patch.object(service._jwks_client, "get_signing_key_from_jwt") as mock_jwks,
            patch("src.modules.auth.services.telegram_oauth_service.jwt.decode", return_value=fake_payload),
        ):
            mock_jwks.return_value = MagicMock(key="fake-key")
            with pytest.raises(AuthenticationError, match="Missing 'id' claim"):
                service.validate_id_token("fake-jwt")


class TestResolveRedirectUri:
    def test_allowed_host_builds_https_uri(self) -> None:
        service = _make_service(allowed_hosts=["api.tokemons.fi"])
        uri = service._resolve_redirect_uri("api.tokemons.fi")
        assert uri == "https://api.tokemons.fi/v1/auth/telegram/callback"

    def test_localhost_builds_http_uri(self) -> None:
        service = _make_service(allowed_hosts=["localhost"])
        uri = service._resolve_redirect_uri("localhost:8000")
        assert uri == "http://localhost:8000/v1/auth/telegram/callback"

    def test_127_0_0_1_builds_http_uri(self) -> None:
        service = _make_service(allowed_hosts=["127.0.0.1"])
        uri = service._resolve_redirect_uri("127.0.0.1:8000")
        assert uri == "http://127.0.0.1:8000/v1/auth/telegram/callback"

    def test_disallowed_host_raises(self) -> None:
        service = _make_service(allowed_hosts=["api.tokemons.fi"])
        with pytest.raises(AuthenticationError, match="not in the allowed hosts list"):
            service._resolve_redirect_uri("evil.example.com")

    def test_empty_allowlist_permits_any_host(self) -> None:
        service = _make_service(allowed_hosts=[])
        uri = service._resolve_redirect_uri("any.example.com")
        assert uri == "https://any.example.com/v1/auth/telegram/callback"

    def test_host_with_port_strips_for_validation(self) -> None:
        service = _make_service(allowed_hosts=["api.tokemons.fi"])
        uri = service._resolve_redirect_uri("api.tokemons.fi:443")
        assert uri == "https://api.tokemons.fi:443/v1/auth/telegram/callback"
