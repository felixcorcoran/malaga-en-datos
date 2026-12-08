from movilidad.forecast import forecast, typical_at
from movilidad.queries import Point

TYPICAL = [Point(h + 0.5, v) for h, v in [(9, 100.0), (10, 60.0), (11, 20.0), (12, 10.0)]]


def test_typical_between_hours() -> None:
    assert typical_at(TYPICAL, 10.0) == 80.0
    assert typical_at(TYPICAL, 5.0) == 100.0
    assert typical_at([], 5.0) is None


def test_the_difference_from_typical_fades() -> None:
    # At 9:30 it has 40 more spaces than usual.
    coming = forecast(TYPICAL, 9.5, 140, most=300)
    assert [(f.hour, f.free_spaces) for f in coming] == [(10, 80), (11, 30), (12, 15)]


def test_never_below_zero_nor_above_the_most_seen() -> None:
    assert [f.free_spaces for f in forecast(TYPICAL, 9.5, 0, most=300)][:1] == [10]
    assert forecast(TYPICAL, 9.5, -500, most=300)[0].free_spaces == 0
    rising = [Point(9.5, 100.0), Point(10.5, 200.0)]
    assert forecast(rising, 9.5, 110, most=110)[0].free_spaces == 110


def test_no_history_no_forecast_and_not_past_midnight() -> None:
    assert forecast([], 9.5, 10, most=10) == []
    late = [Point(23.5, 50.0), Point(0.5, 60.0)]
    assert [f.hour for f in forecast(late, 22.9, None, most=None)] == [23]
    # Without a reading now, it is just the typical value.
    assert forecast(TYPICAL, 9.5, None, most=None)[0].free_spaces == 60
