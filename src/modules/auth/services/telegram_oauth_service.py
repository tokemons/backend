import base64
import hashlib
import secrets
from dataclasses import dataclass
from http import HTTPStatus
from urllib.parse import urlencode

import httpx
import jwt
from jwt import PyJWKClient
from loguru import logger

from src.core.exceptions import AuthenticationError

_AUTHORIZATION_URL = "https://oauth.telegram.org/auth"
_TOKEN_ENDPOINT = "https://oauth.telegram.org/token"  # noqa: S105
_JWKS_URL = "https://oauth.telegram.org/.well-known/jwks.json"


@dataclass(frozen=True)
class TelegramOAuthProfile:
    telegram_id: int
    username: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None


_CALLBACK_PATH = "/v1/auth/telegram/callback"


class TelegramOAuthService:
    def __init__(
        self,
        bot_id: str,
        client_secret: str,
        allowed_hosts: list[str],
        scopes: str = "openid",
    ) -> None:
        self._bot_id = bot_id
        self._client_secret = client_secret
        self._allowed_hosts = allowed_hosts
        self._scopes = scopes
        self._jwks_client = PyJWKClient(_JWKS_URL, cache_keys=True)

    @staticmethod
    def generate_pkce() -> tuple[str, str]:
        """Generate PKCE code_verifier and S256 code_challenge."""
        code_verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        return code_verifier, code_challenge

    @staticmethod
    def generate_state() -> str:
        """Generate random state string for CSRF protection."""
        return secrets.token_urlsafe(32)

    def _resolve_redirect_uri(self, host: str) -> str:
        hostname = host.split(":", maxsplit=1)[0]
        if self._allowed_hosts and hostname not in self._allowed_hosts:
            msg = f"Host '{hostname}' is not in the allowed hosts list"
            raise AuthenticationError(msg)
        scheme = "http" if hostname in ("localhost", "127.0.0.1") else "https"
        return f"{scheme}://{host}{_CALLBACK_PATH}"

    def build_authorization_url(self, state: str, code_challenge: str, host: str) -> str:
        """Build the full OAuth authorization redirect URL."""
        params = {
            "client_id": self._bot_id,
            "redirect_uri": self._resolve_redirect_uri(host),
            "scope": self._scopes,
            "response_type": "code",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"{_AUTHORIZATION_URL}?{urlencode(params)}"

    def _basic_auth_header(self) -> str:
        credentials = f"{self._bot_id}:{self._client_secret}"
        encoded = base64.b64encode(credentials.encode()).decode()
        return f"Basic {encoded}"

    async def exchange_code(self, code: str, code_verifier: str, host: str) -> dict[str, object]:
        """Exchange authorization code for tokens via Telegram token endpoint."""
        payload = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self._resolve_redirect_uri(host),
            "client_id": self._bot_id,
            "code_verifier": code_verifier,
        }
        headers = {"Authorization": self._basic_auth_header()}
        async with httpx.AsyncClient() as client:
            resp = await client.post(_TOKEN_ENDPOINT, data=payload, headers=headers)

        if resp.status_code != HTTPStatus.OK:
            detail = self._extract_error_detail(resp)
            msg = f"Telegram token exchange failed: {detail}"
            raise AuthenticationError(msg)

        token_data: dict[str, object] = resp.json()
        logger.debug("Telegram token exchange response keys: {}", list(token_data.keys()))
        return token_data

    @staticmethod
    def _extract_error_detail(resp: httpx.Response) -> str:
        detail = resp.text
        try:
            error_body = resp.json()
            detail = error_body.get("error_description", error_body.get("error", detail))
        except Exception:
            logger.debug("Failed to parse Telegram OAuth error response body")
        return detail

    def validate_id_token(self, id_token: str) -> TelegramOAuthProfile:
        """Validate id_token via JWKS and return profile from claims."""
        try:
            signing_key = self._jwks_client.get_signing_key_from_jwt(id_token)
            payload = jwt.decode(
                id_token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._bot_id,
            )
        except jwt.PyJWTError as exc:
            msg = f"Invalid Telegram id_token: {exc}"
            raise AuthenticationError(msg) from exc

        logger.debug("Telegram id_token claims: {}", payload)

        telegram_id = payload.get("id")
        if telegram_id is None:
            msg = "Missing 'id' claim in id_token"
            raise AuthenticationError(msg)

        profile = TelegramOAuthProfile(
            telegram_id=int(telegram_id),
            username=payload.get("preferred_username"),
            display_name=payload.get("name"),
            avatar_url=payload.get("picture"),
        )
        logger.info("Telegram OAuth login: id={}, username={}", profile.telegram_id, profile.username)
        return profile
