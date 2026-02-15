import uuid
from datetime import UTC, datetime

from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import AuthenticationError, ForbiddenError
from src.modules.auth.dto import TelegramAuthRequest, TokenResponse, TonProofRequest, UserCreateDTO
from src.modules.auth.models import User
from src.modules.auth.repositories import UserRepository
from src.modules.auth.services.jwt_service import JWTService
from src.modules.auth.services.rbac_service import RBACService
from src.modules.auth.services.telegram_auth_service import TelegramAuthService
from src.modules.auth.services.ton_proof_service import TonProofService


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        user_repo: UserRepository,
        jwt_service: JWTService,
        ton_proof_service: TonProofService,
        telegram_auth_service: TelegramAuthService,
        rbac_service: RBACService,
    ) -> None:
        self._session = session
        self._user_repo = user_repo
        self._jwt = jwt_service
        self._ton_proof = ton_proof_service
        self._telegram_auth = telegram_auth_service
        self._rbac = rbac_service

    async def login_ton(self, request: TonProofRequest, response: Response) -> TokenResponse:
        # For returning users, use known public_key to skip state_init (BR-AUTH-002)
        existing_user = await self._user_repo.get_by_wallet_address(request.address)
        known_public_key = existing_user.public_key if existing_user else None

        public_key = self._ton_proof.verify(request, known_public_key=known_public_key)

        user = existing_user or await self._user_repo.get_by_public_key(public_key)
        if user is None:
            user = await self._create_user(public_key=public_key)

        # Update wallet_addresses if new address
        if request.address not in user.wallet_addresses:
            user.wallet_addresses = [*user.wallet_addresses, request.address]
            await self._session.flush()

        await self._handle_ban_status(user)
        return self._issue_tokens(user, response)

    async def login_telegram(self, auth_data: TelegramAuthRequest, response: Response) -> TokenResponse:
        telegram_id = self._telegram_auth.verify(auth_data)

        user = await self._user_repo.get_by_telegram_id(telegram_id)
        if user is None:
            user = await self._create_user(telegram_id=telegram_id)

        # Update username if changed
        if auth_data.username and auth_data.username != user.username:
            user.username = auth_data.username
            await self._session.flush()

        await self._handle_ban_status(user)
        return self._issue_tokens(user, response)

    async def refresh(self, refresh_token: str, response: Response) -> TokenResponse:
        payload = self._jwt.validate_token(refresh_token, expected_type="refresh")
        sub = payload.get("sub")
        if not isinstance(sub, str):
            msg = "Invalid token payload"
            raise AuthenticationError(msg)

        user = await self._user_repo.get_by_id(uuid.UUID(sub))
        if user is None:
            msg = "User not found"
            raise AuthenticationError(msg)

        await self._handle_ban_status(user)
        return self._issue_tokens(user, response)

    def logout(self, response: Response) -> None:
        self._jwt.clear_auth_cookies(response)

    async def _create_user(
        self,
        public_key: str | None = None,
        telegram_id: int | None = None,
    ) -> User:
        create_dto = UserCreateDTO(public_key=public_key, telegram_id=telegram_id)
        model = User(**create_dto.model_dump())
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)

        await self._rbac.assign_role(model.id, "player")

        # Re-fetch with relationships loaded
        user = await self._user_repo.get_by_id(model.id)
        if user is None:  # pragma: no cover
            msg = "Failed to create user"
            raise AuthenticationError(msg)
        return user

    async def _handle_ban_status(self, user: User) -> None:
        if not user.is_banned:
            return

        # Auto-expire temporary bans (BR-AUTH-014)
        if user.banned_until is not None and user.banned_until <= datetime.now(tz=UTC):
            user.is_banned = False
            user.banned_until = None
            user.ban_reason = None
            await self._session.flush()
            return

        msg = f"User is banned: {user.ban_reason}"
        raise ForbiddenError(msg)

    def _issue_tokens(self, user: User, response: Response) -> TokenResponse:
        permissions = user.permission_slugs
        access_token = self._jwt.create_access_token(user.id, permissions)
        refresh_token = self._jwt.create_refresh_token(user.id)
        self._jwt.set_auth_cookies(response, access_token, refresh_token)
        return TokenResponse(access_token=access_token)
