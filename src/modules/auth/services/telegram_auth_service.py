import hashlib
import hmac
import time
from typing import TYPE_CHECKING

from src.core.exceptions import AuthenticationError

if TYPE_CHECKING:
    from src.modules.auth.dto import TelegramAuthRequest


class TelegramAuthService:
    def __init__(self, bot_token: str, auth_ttl_seconds: int) -> None:
        self._secret_key = hashlib.sha256(bot_token.encode()).digest()
        self._auth_ttl_seconds = auth_ttl_seconds

    def verify(self, auth_data: TelegramAuthRequest) -> int:
        if time.time() - auth_data.auth_date > self._auth_ttl_seconds:
            msg = "Telegram auth data has expired"
            raise AuthenticationError(msg)

        data_dict = auth_data.model_dump(exclude={"hash"})
        check_items = sorted(f"{k}={v}" for k, v in data_dict.items() if v is not None)
        data_check_string = "\n".join(check_items)

        computed = hmac.new(self._secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

        if not hmac.compare_digest(computed, auth_data.hash):
            msg = "Invalid Telegram auth hash"
            raise AuthenticationError(msg)

        return auth_data.id
