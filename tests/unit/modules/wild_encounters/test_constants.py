from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from src.core.constants import TimePeriod, get_current_time_period
from src.modules.wild_encounters.constants import (
    calculate_wild_max_hp,
    calculate_wild_stat,
)


class TestGetCurrentTimePeriod:
    @pytest.mark.parametrize(
        ("hour", "expected"),
        [
            (5, TimePeriod.NIGHT),
            (6, TimePeriod.DAWN),
            (9, TimePeriod.DAWN),
            (10, TimePeriod.DAY),
            (17, TimePeriod.DAY),
            (18, TimePeriod.DUSK),
            (20, TimePeriod.DUSK),
            (21, TimePeriod.NIGHT),
            (0, TimePeriod.NIGHT),
            (23, TimePeriod.NIGHT),
        ],
    )
    def test_time_period_boundaries(self, hour: int, expected: TimePeriod) -> None:
        mock_dt = datetime(2026, 1, 1, hour, 0, 0, tzinfo=UTC)
        with patch("src.core.constants.datetime") as mock_datetime:
            mock_datetime.now.return_value = mock_dt
            mock_datetime.side_effect = datetime
            result = get_current_time_period()

        assert result == expected


class TestCalculateWildMaxHp:
    def test_formula(self) -> None:
        assert calculate_wild_max_hp(base_hp=45, level=5) == 70

    def test_level_one(self) -> None:
        assert calculate_wild_max_hp(base_hp=100, level=1) == 105


class TestCalculateWildStat:
    def test_formula(self) -> None:
        assert calculate_wild_stat(base_stat=50, level=5) == 60

    def test_level_one(self) -> None:
        assert calculate_wild_stat(base_stat=30, level=1) == 32
