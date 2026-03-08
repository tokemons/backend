from dishka import FromDishka
from fastapi import APIRouter, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import AuthenticationError
from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import DetailResponse
from src.modules.auth.dto import (
    TelegramAuthRequest,
    TelegramMiniAppRequest,
    TokenResponse,
    TonProofRequest,
    UserReadDTO,
)
from src.modules.auth.models import User
from src.modules.auth.services.auth_service import AuthService
from src.modules.auth.services.jwt_service import JWTService
from src.modules.auth.services.telegram_mini_app_service import TelegramMiniAppService

auth_router = APIRouter(prefix="/auth", tags=["auth"], route_class=AuthAwareDishkaRoute)


@auth_router.post("/ton-proof")
async def login_ton(
    data: TonProofRequest,
    response: Response,
    service: FromDishka[AuthService],
    session: FromDishka[AsyncSession],
    current_user: FromDishka[User | None],
) -> TokenResponse:
    result = await service.login_ton(data, response, current_user=current_user)
    await session.commit()
    return result


@auth_router.post("/telegram")
async def login_telegram(
    data: TelegramAuthRequest,
    response: Response,
    service: FromDishka[AuthService],
    session: FromDishka[AsyncSession],
    current_user: FromDishka[User | None],
) -> TokenResponse:
    result = await service.login_telegram(data, response, current_user=current_user)
    await session.commit()
    return result


@auth_router.post("/telegram-mini-app")
async def login_telegram_mini_app(
    data: TelegramMiniAppRequest,
    response: Response,
    service: FromDishka[AuthService],
    mini_app_service: FromDishka[TelegramMiniAppService],
    session: FromDishka[AsyncSession],
    current_user: FromDishka[User | None],
) -> TokenResponse:
    profile = mini_app_service.verify(data.init_data)
    result = await service.login_telegram_profile(profile, response, current_user=current_user)
    await session.commit()
    return result


@auth_router.post("/refresh")
async def refresh_token(
    request: Request,
    response: Response,
    service: FromDishka[AuthService],
    session: FromDishka[AsyncSession],
) -> TokenResponse:
    refresh_tok = request.cookies.get("refresh_token")
    if not refresh_tok:
        msg = "No refresh token provided"
        raise AuthenticationError(msg)
    result = await service.refresh(refresh_tok, response)
    await session.commit()
    return result


@auth_router.post("/logout")
async def logout(
    _user: FromDishka[User],
    response: Response,
    jwt_service: FromDishka[JWTService],
) -> DetailResponse:
    jwt_service.clear_auth_cookies(response)
    return DetailResponse(detail="ok")


@auth_router.get("/me")
async def get_me(user: FromDishka[User]) -> UserReadDTO:
    return UserReadDTO.model_validate(user)
