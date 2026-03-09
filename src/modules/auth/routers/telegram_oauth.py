import html as html_mod
import json
import uuid

from dishka import FromDishka
from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.core.di import DishkaRoute
from src.core.exceptions import AuthenticationError, ValidationError
from src.modules.auth.models import User
from src.modules.auth.repositories import UserRepository
from src.modules.auth.services.auth_service import AuthService
from src.modules.auth.services.jwt_service import JWTService
from src.modules.auth.services.telegram_oauth_service import TelegramOAuthService

telegram_oauth_router = APIRouter(prefix="/auth/telegram", route_class=DishkaRoute)

_COOKIE_PATH = "/v1/auth/telegram/callback"
_COOKIE_MAX_AGE = 600
_COOKIE_ORIGIN_KEY = "oauth_origin"
_COOKIE_LINK_KEY = "oauth_link_token"


def _error_html(title: str, message: str, target_origin: str | None = None) -> HTMLResponse:
    safe_message = html_mod.escape(message)
    js_safe_message = json.dumps(message)
    if target_origin:
        safe_origin = json.dumps(target_origin)
        msg = f'{{type:"telegram_oauth_error",error:{js_safe_message}}}'
        script = f"window.opener&&window.opener.postMessage({msg},{safe_origin});window.close();"
    else:
        script = "window.close();"
    html = f"""<!DOCTYPE html>
<html><head><title>{html_mod.escape(title)}</title></head>
<body><script>
{script}
</script><p>{safe_message}</p></body></html>"""
    return HTMLResponse(content=html)


def _success_html(access_token: str, target_origin: str | None = None) -> HTMLResponse:
    js_safe_token = json.dumps(access_token)
    if target_origin:
        safe_origin = json.dumps(target_origin)
        msg = f'{{type:"telegram_oauth_success",access_token:{js_safe_token}}}'
        script = f"window.opener&&window.opener.postMessage({msg},{safe_origin});window.close();"
    else:
        script = "window.close();"
    return HTMLResponse(
        content=f"""<!DOCTYPE html>
<html><head><title>Telegram Auth Success</title></head>
<body><script>
{script}
</script><p>Authentication successful. This window will close automatically.</p></body></html>"""
    )


def _validate_callback_request(
    request: Request,
    target_origin: str | None = None,
) -> tuple[str, str, str] | HTMLResponse:
    """Validate state, verifier cookies and extract code. Returns (code, state, verifier) or error HTML."""
    saved_state = request.cookies.get("oauth_state")
    code_verifier = request.cookies.get("oauth_verifier")

    if not saved_state or not code_verifier:
        return _error_html("Session Expired", "Session expired, please try again", target_origin)

    query_state = request.query_params.get("state")
    if query_state != saved_state:
        return _error_html("CSRF Error", "Invalid OAuth state (CSRF)", target_origin)

    code = request.query_params.get("code")
    if not code:
        error = request.query_params.get("error", "Unknown error")
        return _error_html("OAuth Error", str(error), target_origin)

    return code, saved_state, code_verifier


async def _resolve_link_user(
    request: Request,
    jwt_service: JWTService,
    session: AsyncSession,
) -> User | None:
    """Resolve user from oauth_link_token cookie. Returns None on any failure (silent fallback)."""
    token = request.cookies.get(_COOKIE_LINK_KEY)
    if not token:
        return None

    try:
        payload = jwt_service.validate_token(token, expected_type="access")
    except AuthenticationError:
        return None

    sub = payload.get("sub")
    if not isinstance(sub, str):
        return None

    try:
        user_id = uuid.UUID(sub)
    except ValueError:
        return None

    user_repo = UserRepository(session)
    return await user_repo.get_by_id(user_id)


@telegram_oauth_router.get("/login", include_in_schema=False)
async def telegram_oauth_login(
    request: Request,
    oauth_service: FromDishka[TelegramOAuthService],
    jwt_service: FromDishka[JWTService],
    origin: str | None = None,
    token: str | None = None,
) -> RedirectResponse:
    host = request.headers.get("host", "")

    # Validate frontend origin for postMessage
    target_origin: str | None = None
    if origin:
        allowed = settings.allowed_frontend_origins
        if allowed and origin not in allowed:
            msg = f"Origin '{origin}' is not allowed"
            raise ValidationError(msg)
        target_origin = origin

    code_verifier, code_challenge = oauth_service.generate_pkce()
    state = oauth_service.generate_state()
    authorization_url = oauth_service.build_authorization_url(state, code_challenge, host)

    response = RedirectResponse(url=authorization_url, status_code=302)
    response.set_cookie(
        key="oauth_state",
        value=state,
        max_age=_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        path=_COOKIE_PATH,
    )
    response.set_cookie(
        key="oauth_verifier",
        value=code_verifier,
        max_age=_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        path=_COOKIE_PATH,
    )
    if target_origin:
        response.set_cookie(
            key=_COOKIE_ORIGIN_KEY,
            value=target_origin,
            max_age=_COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
            path=_COOKIE_PATH,
        )

    # Store JWT for account linking (validate before storing)
    if token:
        try:
            jwt_service.validate_token(token, expected_type="access")
            response.set_cookie(
                key=_COOKIE_LINK_KEY,
                value=token,
                max_age=_COOKIE_MAX_AGE,
                httponly=True,
                samesite="lax",
                path=_COOKIE_PATH,
            )
        except AuthenticationError:
            pass  # Invalid token — proceed as normal login

    return response


@telegram_oauth_router.get("/callback", include_in_schema=False)
async def telegram_oauth_callback(
    request: Request,
    oauth_service: FromDishka[TelegramOAuthService],
    auth_service: FromDishka[AuthService],
    jwt_service: FromDishka[JWTService],
    session: FromDishka[AsyncSession],
    current_user: FromDishka[User | None],
) -> HTMLResponse:
    target_origin = request.cookies.get(_COOKIE_ORIGIN_KEY)

    validated = _validate_callback_request(request, target_origin)
    if isinstance(validated, HTMLResponse):
        return validated
    code, _state, code_verifier = validated

    # Exchange code and validate id_token
    host = request.headers.get("host", "")
    try:
        token_data = await oauth_service.exchange_code(code, code_verifier, host)
        id_token = token_data.get("id_token")
        if not isinstance(id_token, str):
            return _error_html("Invalid Response", "No id_token in response", target_origin)
        profile = oauth_service.validate_id_token(id_token)
    except AuthenticationError as exc:
        return _error_html("OAuth Error", exc.detail, target_origin)

    # Resolve link user from cookie if current_user not available via DI
    if current_user is None:
        current_user = await _resolve_link_user(request, jwt_service, session)

    # Issue app tokens
    auth_response = Response()
    token_response = await auth_service.login_telegram_profile(profile, auth_response, current_user=current_user)
    await session.commit()

    html_response = _success_html(token_response.access_token, target_origin)

    # Forward auth cookies from auth_response
    for header_value in auth_response.headers.getlist("set-cookie"):
        html_response.headers.append("set-cookie", header_value)

    # Clear OAuth cookies
    html_response.delete_cookie("oauth_state", path=_COOKIE_PATH)
    html_response.delete_cookie("oauth_verifier", path=_COOKIE_PATH)
    html_response.delete_cookie(_COOKIE_ORIGIN_KEY, path=_COOKIE_PATH)
    html_response.delete_cookie(_COOKIE_LINK_KEY, path=_COOKIE_PATH)

    return html_response
