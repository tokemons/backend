from fastapi import APIRouter, Request, Response

from src.core.exceptions import AuthenticationError
from src.core.types.dto import DetailResponse
from src.modules.auth.dependencies import CurrentUser, DBSession
from src.modules.auth.dto import (
    TelegramAuthRequest,
    TokenResponse,
    TonProofRequest,
    UserReadDTO,
)
from src.modules.auth.repositories import UserRepository
from src.modules.auth.services.auth_service import AuthService
from src.modules.auth.services.jwt_service import JWTService
from src.modules.auth.services.telegram_auth_service import TelegramAuthService
from src.modules.auth.services.ton_proof_service import TonProofService

auth_router = APIRouter(prefix="/auth", tags=["auth"])


async def _get_auth_service(request: Request, session: DBSession) -> AuthService:
    container = request.state.dishka_container
    jwt_service = await container.get(JWTService)
    ton_proof_service = await container.get(TonProofService)
    telegram_auth_service = await container.get(TelegramAuthService)
    user_repo = UserRepository(session)
    return AuthService(
        session=session,
        user_repo=user_repo,
        jwt_service=jwt_service,
        ton_proof_service=ton_proof_service,
        telegram_auth_service=telegram_auth_service,
    )


@auth_router.post("/ton-proof")
async def login_ton(
    data: TonProofRequest,
    request: Request,
    response: Response,
    session: DBSession,
) -> TokenResponse:
    service = await _get_auth_service(request, session)
    result = await service.login_ton(data, response)
    await session.commit()
    return result


@auth_router.post("/telegram")
async def login_telegram(
    data: TelegramAuthRequest,
    request: Request,
    response: Response,
    session: DBSession,
) -> TokenResponse:
    service = await _get_auth_service(request, session)
    result = await service.login_telegram(data, response)
    await session.commit()
    return result


@auth_router.post("/refresh")
async def refresh_token(
    request: Request,
    response: Response,
    session: DBSession,
) -> TokenResponse:
    refresh_tok = request.cookies.get("refresh_token")
    if not refresh_tok:
        msg = "No refresh token provided"
        raise AuthenticationError(msg)
    service = await _get_auth_service(request, session)
    result = await service.refresh(refresh_tok, response)
    await session.commit()
    return result


@auth_router.post("/logout")
async def logout(
    _user: CurrentUser,
    request: Request,
    response: Response,
) -> DetailResponse:
    container = request.state.dishka_container
    jwt_service: JWTService = await container.get(JWTService)
    jwt_service.clear_auth_cookies(response)
    return DetailResponse(detail="ok")


@auth_router.get("/me")
async def get_me(user: CurrentUser) -> UserReadDTO:
    return UserReadDTO.model_validate(user)
