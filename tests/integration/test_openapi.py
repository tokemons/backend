"""Integration tests for OpenAPI schema security markers."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from httpx import AsyncClient


async def test_openapi_has_bearer_auth_scheme(api_client: AsyncClient) -> None:
    """BearerAuth must appear in components/securitySchemes."""
    response = await api_client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    schemes = schema["components"]["securitySchemes"]
    assert "BearerAuth" in schemes
    assert schemes["BearerAuth"]["type"] == "http"
    assert schemes["BearerAuth"]["scheme"] == "bearer"


async def test_auth_me_has_required_security(api_client: AsyncClient) -> None:
    """/v1/auth/me requires authentication."""
    response = await api_client.get("/openapi.json")
    schema = response.json()
    me_op = schema["paths"]["/v1/auth/me"]["get"]
    assert me_op["security"] == [{"BearerAuth": []}]


async def test_auth_ton_proof_has_optional_security(api_client: AsyncClient) -> None:
    """/v1/auth/ton-proof has optional security (login or link wallet)."""
    response = await api_client.get("/openapi.json")
    schema = response.json()
    ton_op = schema["paths"]["/v1/auth/ton-proof"]["post"]
    assert ton_op["security"] == [{}, {"BearerAuth": []}]


async def test_optional_auth_has_empty_and_bearer(api_client: AsyncClient) -> None:
    """Endpoints with User | None get [{}, {"BearerAuth": []}]."""
    response = await api_client.get("/openapi.json")
    schema = response.json()
    # creature species list uses FromDishka[User | None]
    species_op = schema["paths"]["/v1/creatures/species"]["get"]
    assert species_op["security"] == [{}, {"BearerAuth": []}]


async def test_health_is_public(api_client: AsyncClient) -> None:
    """/v1/health has no security markers."""
    response = await api_client.get("/openapi.json")
    schema = response.json()
    health_op = schema["paths"]["/v1/health"]["get"]
    assert "security" not in health_op
