"""Shared helpers for unit-testing repositories with a mocked AsyncSession."""

from __future__ import annotations

from unittest.mock import MagicMock


def make_scalar_result(value: object) -> MagicMock:
    """Mock result whose ``.scalar_one_or_none()`` returns *value*."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def make_scalars_result(values: list[object]) -> MagicMock:
    """Mock result whose ``.scalars().all()`` returns *values*."""
    result = MagicMock()
    scalars_mock = MagicMock()
    scalars_mock.all.return_value = values
    result.scalars.return_value = scalars_mock
    return result


def make_scalar_one_result(value: object) -> MagicMock:
    """Mock result whose ``.scalar_one()`` returns *value*."""
    result = MagicMock()
    result.scalar_one.return_value = value
    return result


def make_count_result(count: int) -> MagicMock:
    """Mock result whose ``.scalar_one()`` returns *count*."""
    return make_scalar_one_result(count)


def make_rowcount_result(rowcount: int) -> MagicMock:
    """Mock result with ``.rowcount`` attribute."""
    result = MagicMock()
    result.rowcount = rowcount
    return result
