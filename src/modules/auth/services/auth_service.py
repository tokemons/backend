import uuid
from typing import TYPE_CHECKING

from src.core.exceptions import AuthenticationError, ConflictError
from src.modules.auth.dto import TelegramAuthRequest, TokenResponse, TonProofRequest, UserCreateDTO
from src.modules.auth.models import User
from src.modules.auth.services import rbac_service

if TYPE_CHECKING:
    from fastapi.responses import Response
    from sqlalchemy.ext.asyncio import AsyncSession

    from src.modules.auth.repositories import UserRepository
    from src.modules.auth.services.jwt_service import JWTService
    from src.modules.auth.services.telegram_auth_service import TelegramAuthService
    from src.modules.auth.services.telegram_oauth_service import TelegramOAuthProfile
    from src.modules.auth.services.ton_proof_service import TonProofService


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        user_repo: UserRepository,
        jwt_service: JWTService,
        ton_proof_service: TonProofService,
        telegram_auth_service: TelegramAuthService,
    ) -> None:
        self._session = session
        self._user_repo = user_repo
        self._jwt = jwt_service
        self._ton_proof = ton_proof_service
        self._telegram_auth = telegram_auth_service

    async def _resolve_user_for_linking(
        self,
        current_user: User | None,
        existing_user: User | None,
    ) -> User | None:
        """Determine which user record to use.

        Returns user to use, or None if a new user should be created.
        """
        if current_user is None:
            return existing_user  # None → caller creates new

        if existing_user is None:
            return current_user  # link to current

        if existing_user.id == current_user.id:
            return existing_user  # same user, normal login

        msg = "This identity is already linked to another account"
        raise ConflictError(msg)

    async def login_ton(
        self,
        request: TonProofRequest,
        response: Response,
        current_user: User | None = None,
    ) -> TokenResponse:
        # For returning users, use known public_key to skip state_init (BR-AUTH-002)
        existing_user = await self._user_repo.get_by_wallet_address(request.address)
        known_public_key = existing_user.public_key if existing_user else None
        # Fallback to client-provided key for new users
        verification_key = known_public_key or request.public_key

        public_key = self._ton_proof.verify(request, known_public_key=verification_key)

        user = existing_user or await self._user_repo.get_by_public_key(public_key)
        user = await self._resolve_user_for_linking(current_user, user)
        if user is None:
            user = await self._create_user(public_key=public_key)
        elif user.public_key is None:
            user.public_key = public_key
            await self._session.flush()
        elif user.public_key != public_key:
            msg = "Account already has a different public_key linked"
            raise ConflictError(msg)

        # Update wallet_addresses if new address
        if request.address not in user.wallet_addresses:
            user.wallet_addresses = [*user.wallet_addresses, request.address]
            await self._session.flush()

        await self._handle_ban_status(user)
        return self._issue_tokens(user, response)

    async def login_telegram(
        self,
        auth_data: TelegramAuthRequest,
        response: Response,
        current_user: User | None = None,
    ) -> TokenResponse:
        telegram_id = self._telegram_auth.verify(auth_data)

        existing_user = await self._user_repo.get_by_telegram_id(telegram_id)
        user = await self._resolve_user_for_linking(current_user, existing_user)
        if user is None:
            user = await self._create_user(telegram_id=telegram_id)
        elif user.telegram_id is None:
            user.telegram_id = telegram_id
            await self._session.flush()
        elif user.telegram_id != telegram_id:
            msg = "Account already has a different telegram_id linked"
            raise ConflictError(msg)

        # Update username if changed
        if auth_data.username and auth_data.username != user.username:
            user.username = auth_data.username
            await self._session.flush()

        await self._handle_ban_status(user)
        return self._issue_tokens(user, response)

    async def login_telegram_profile(
        self,
        profile: TelegramOAuthProfile,
        response: Response,
        current_user: User | None = None,
    ) -> TokenResponse:
        existing_user = await self._user_repo.get_by_telegram_id(profile.telegram_id)
        user = await self._resolve_user_for_linking(current_user, existing_user)
        if user is None:
            user = await self._create_user(telegram_id=profile.telegram_id)
        elif user.telegram_id is None:
            user.telegram_id = profile.telegram_id
            await self._session.flush()
        elif user.telegram_id != profile.telegram_id:
            msg = "Account already has a different telegram_id linked"
            raise ConflictError(msg)

        # Update profile fields from OAuth claims
        changed = False
        if profile.username and profile.username != user.username:
            user.username = profile.username
            changed = True
        if profile.display_name and profile.display_name != user.display_name:
            user.display_name = profile.display_name
            changed = True
        if profile.avatar_url and profile.avatar_url != user.avatar_url:
            user.avatar_url = profile.avatar_url
            changed = True
        if changed:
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
        instance = User(**create_dto.model_dump())
        self._session.add(instance)
        await self._session.flush()
        await self._session.refresh(instance)

        await rbac_service.assign_role(self._session, instance.id, "player")

        # Re-fetch with relationships loaded
        user = await self._user_repo.get_by_id(instance.id)
        if user is None:  # pragma: no cover
            msg = "Failed to create user"
            raise AuthenticationError(msg)
        return user

    async def _handle_ban_status(self, user: User) -> None:
        if user.clear_expired_ban():
            await self._session.flush()

    def _issue_tokens(self, user: User, response: Response) -> TokenResponse:
        permissions = user.permission_slugs
        access_token = self._jwt.create_access_token(user.id, permissions)
        refresh_token = self._jwt.create_refresh_token(user.id)
        self._jwt.set_auth_cookies(response, access_token, refresh_token)
        return TokenResponse(access_token=access_token)
