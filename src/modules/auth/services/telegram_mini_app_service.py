import hashlib
import hmac
import json
import time
from urllib.parse import parse_qs

from src.core.exceptions import AuthenticationError
from src.modules.auth.services.telegram_oauth_service import TelegramOAuthProfile


class TelegramMiniAppService:
    def __init__(self, bot_token: str, auth_ttl_seconds: int) -> None:
        self._secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        self._auth_ttl_seconds = auth_ttl_seconds

    def verify(self, init_data: str) -> TelegramOAuthProfile:
        parsed = parse_qs(init_data, keep_blank_values=True)

        hash_list = parsed.pop("hash", None)
        if not hash_list:
            msg = "Missing hash in init_data"
            raise AuthenticationError(msg)
        received_hash = hash_list[0]

        # Build data_check_string: sorted "key=value" pairs joined by \n
        check_items = sorted(f"{k}={v[0]}" for k, v in parsed.items())
        data_check_string = "\n".join(check_items)

        computed = hmac.new(self._secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(computed, received_hash):
            msg = "Invalid Telegram Mini App hash"
            raise AuthenticationError(msg)

        # Check auth_date TTL
        auth_date_list = parsed.get("auth_date")
        if not auth_date_list:
            msg = "Missing auth_date in init_data"
            raise AuthenticationError(msg)
        auth_date = int(auth_date_list[0])
        if time.time() - auth_date > self._auth_ttl_seconds:
            msg = "Telegram Mini App auth data has expired"
            raise AuthenticationError(msg)

        # Parse user JSON
        user_list = parsed.get("user")
        if not user_list:
            msg = "Missing user in init_data"
            raise AuthenticationError(msg)

        return self._parse_user_profile(user_list[0])

    def _parse_user_profile(self, user_json: str) -> TelegramOAuthProfile:
        try:
            user_data = json.loads(user_json)
        except json.JSONDecodeError as exc:
            msg = "Invalid user JSON in init_data"
            raise AuthenticationError(msg) from exc

        telegram_id = user_data.get("id")
        if telegram_id is None:
            msg = "Missing 'id' in user data"
            raise AuthenticationError(msg)

        first_name = user_data.get("first_name", "")
        last_name = user_data.get("last_name")
        display_name = f"{first_name} {last_name}".strip() if last_name else first_name

        return TelegramOAuthProfile(
            telegram_id=int(telegram_id),
            username=user_data.get("username"),
            display_name=display_name or None,
            avatar_url=user_data.get("photo_url"),
        )
