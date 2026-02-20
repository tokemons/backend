from src.modules.maps.constants import Weather


def test_weather_enum_values() -> None:
    expected = {"clear", "sun", "rain", "sandstorm", "hail"}
    actual = {w.value for w in Weather}
    assert actual == expected


def test_weather_enum_is_string() -> None:
    for w in Weather:
        assert isinstance(w.value, str)
