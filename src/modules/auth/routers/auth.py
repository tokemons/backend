from fastapi import APIRouter, Request, Response

from src.core.exceptions import AuthenticationError
from src.modules.auth.dependencies import CurrentUser, DBSession
from src.modules.auth.dto import (
    TelegramAuthRequest,
    TokenResponse,
    TonProofRequest,
    UserReadDTO,
)
from src.modules.auth.factories import create_auth_service, create_jwt_service

auth_router = APIRouter(prefix="/auth", tags=["auth"])


@auth_router.post("/ton-proof")
async def login_ton(
    data: TonProofRequest,
    response: Response,
    session: DBSession,
) -> TokenResponse:
    service = create_auth_service(session)
    result = await service.login_ton(data, response)
    await session.commit()
    return result


@auth_router.post("/telegram")
async def login_telegram(
    data: TelegramAuthRequest,
    response: Response,
    session: DBSession,
) -> TokenResponse:
    service = create_auth_service(session)
    result = await service.login_telegram(data, response)
    await session.commit()
    return result


@auth_router.post("/refresh")
async def refresh_token(
    request: Request,
    response: Response,
    session: DBSession,
) -> TokenResponse:
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        msg = "No refresh token provided"
        raise AuthenticationError(msg)
    service = create_auth_service(session)
    result = await service.refresh(refresh_token, response)
    await session.commit()
    return result


@auth_router.post("/logout")
async def logout(
    _user: CurrentUser,
    response: Response,
) -> dict[str, str]:
    jwt_service = create_jwt_service()
    jwt_service.clear_auth_cookies(response)
    return {"detail": "ok"}


@auth_router.get("/me")
async def get_me(user: CurrentUser) -> UserReadDTO:
    return UserReadDTO.model_validate(user)
