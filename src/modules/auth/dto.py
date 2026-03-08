import uuid
from datetime import datetime

from pydantic import Field, model_validator

from src.core.types.dto import BaseDTO


class TonProofPayload(BaseDTO):
    domain: str = Field(max_length=253)
    timestamp: int
    payload: str
    signature: str = Field(pattern=r"^[A-Za-z0-9+/]*={0,2}$")
    state_init: str | None = None


class TonProofRequest(BaseDTO):
    address: str = Field(pattern=r"^-?\d+:[0-9a-fA-F]{64}$")
    proof: TonProofPayload
    public_key: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{64}$")


class TelegramAuthRequest(BaseDTO):
    id: int
    first_name: str
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None
    auth_date: int = Field(gt=0)
    hash: str


class TelegramMiniAppRequest(BaseDTO):
    init_data: str


class TokenResponse(BaseDTO):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 — "bearer" is a token type, not a password


class UserCreateDTO(BaseDTO):
    public_key: str | None = None
    telegram_id: int | None = None

    @model_validator(mode="after")
    def at_least_one_auth_method(self) -> "UserCreateDTO":
        if self.public_key is None and self.telegram_id is None:
            msg = "At least one of public_key or telegram_id must be provided"
            raise ValueError(msg)
        return self


class UserReadDTO(BaseDTO):
    id: uuid.UUID
    public_key: str | None
    telegram_id: int | None
    wallet_addresses: list[str]
    username: str | None
    display_name: str | None
    avatar_url: str | None
    is_banned: bool
    banned_until: datetime | None
    ban_reason: str | None
    created_at: datetime
    updated_at: datetime
    roles: list[str] = Field(validation_alias="role_slugs", default=[])
    permissions: list[str] = Field(validation_alias="permission_slugs", default=[])


class BanRequestDTO(BaseDTO):
    reason: str
    duration_hours: int | None = Field(default=None, ge=1)


class RoleAssignDTO(BaseDTO):
    role_slug: str


class RoleReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    description: str | None
    permissions: list[str] = Field(validation_alias="permission_slugs", default=[])


class PermissionReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    description: str | None
