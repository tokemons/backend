"""Tests for OpenAPI security scheme classification and route integration."""

from typing import Annotated

import pytest
from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute, _classify_endpoint_auth
from src.modules.auth.models import User

# ── _classify_endpoint_auth ──────────────────────────────────────────


class TestClassifyEndpointAuth:
    def test_required_when_from_dishka_user(self) -> None:
        async def endpoint(_user: FromDishka[User]) -> dict[str, str]:
            return {}

        assert _classify_endpoint_auth(endpoint) == "required"

    def test_optional_when_from_dishka_user_or_none(self) -> None:
        async def endpoint(_user: FromDishka[User | None]) -> dict[str, str]:
            return {}

        assert _classify_endpoint_auth(endpoint) == "optional"

    def test_public_when_no_user_dependency(self) -> None:
        async def endpoint(_session: FromDishka[AsyncSession]) -> dict[str, str]:
            return {}

        assert _classify_endpoint_auth(endpoint) == "public"

    def test_public_when_no_dishka_deps(self) -> None:
        async def endpoint(_x: int) -> dict[str, str]:
            return {}

        assert _classify_endpoint_auth(endpoint) == "public"

    def test_required_takes_priority_over_optional(self) -> None:
        async def endpoint(
            _user: FromDishka[User],
            _opt: FromDishka[User | None],
        ) -> dict[str, str]:
            return {}

        assert _classify_endpoint_auth(endpoint) == "required"

    def test_public_for_plain_annotated(self) -> None:
        async def endpoint(_x: Annotated[int, "metadata"]) -> dict[str, str]:
            return {}

        assert _classify_endpoint_auth(endpoint) == "public"


# ── AuthAwareDishkaRoute ─────────────────────────────────────────────


class TestAuthAwareDishkaRoute:
    def _make_route(
        self,
        endpoint: object,
        path: str = "/test",
        **kwargs: object,
    ) -> AuthAwareDishkaRoute:
        router = APIRouter(route_class=AuthAwareDishkaRoute)
        router.add_api_route(path, endpoint, **kwargs)  # type: ignore[arg-type]
        route = router.routes[-1]
        assert isinstance(route, AuthAwareDishkaRoute)
        return route

    def test_required_endpoint_has_security_marker(self) -> None:
        async def endpoint(_user: FromDishka[User]) -> dict[str, str]:
            return {}

        route = self._make_route(endpoint)
        assert route.openapi_extra == {"security": [{"BearerAuth": []}]}

    def test_optional_endpoint_has_security_marker(self) -> None:
        async def endpoint(_user: FromDishka[User | None]) -> dict[str, str]:
            return {}

        route = self._make_route(endpoint)
        assert route.openapi_extra == {"security": [{}, {"BearerAuth": []}]}

    def test_public_endpoint_has_no_security_marker(self) -> None:
        async def endpoint(_session: FromDishka[AsyncSession]) -> dict[str, str]:
            return {}

        route = self._make_route(endpoint)
        assert route.openapi_extra is None

    @pytest.mark.parametrize(
        "methods",
        [["GET"], ["POST"], ["PUT"], ["DELETE"], ["PATCH"]],
    )
    def test_works_with_all_http_methods(self, methods: list[str]) -> None:
        async def endpoint(_user: FromDishka[User]) -> dict[str, str]:
            return {}

        route = self._make_route(endpoint, methods=methods)
        assert route.openapi_extra == {"security": [{"BearerAuth": []}]}
