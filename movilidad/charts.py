"""A day as an SVG line chart, drawn on the server: no chart library, no JavaScript."""

from dataclasses import dataclass

from .queries import Point

WIDTH, HEIGHT = 640, 220
LEFT, RIGHT, TOP, BOTTOM = 36, 16, 10, 24


@dataclass(frozen=True)
class Tick:
    position: float
    label: str


@dataclass(frozen=True)
class DayChart:
    width: int
    height: int
    today: str  # SVG path
    typical: str
    x_ticks: list[Tick]
    y_ticks: list[Tick]
    plot_left: int
    plot_right: int
    plot_top: int
    plot_bottom: int
    empty: bool


def _nice_top(value: float) -> int:
    for step in (5, 10, 20, 50, 100, 200, 500, 1000):
        if value <= step * 5:
            return max(step, int(-(-value // step) * step))
    return int(value) + 1


def day_chart(today: list[Point], typical: list[Point]) -> DayChart:
    top_value = _nice_top(max((p.value for p in today + typical), default=0) or 1)
    plot_w, plot_h = WIDTH - LEFT - RIGHT, HEIGHT - TOP - BOTTOM

    def x(hour: float) -> float:
        return round(LEFT + plot_w * hour / 24, 1)

    def y(value: float) -> float:
        return round(TOP + plot_h * (1 - value / top_value), 1)

    def path(points: list[Point]) -> str:
        return " ".join(
            f"{'M' if i == 0 else 'L'}{x(p.hour)},{y(p.value)}" for i, p in enumerate(points)
        )

    steps = 4
    return DayChart(
        width=WIDTH,
        height=HEIGHT,
        today=path(today),
        typical=path(typical),
        x_ticks=[Tick(x(h), f"{h}h") for h in range(0, 25, 3)],
        y_ticks=[
            Tick(y(top_value * i / steps), f"{top_value * i // steps}") for i in range(steps + 1)
        ],
        plot_left=LEFT,
        plot_right=WIDTH - RIGHT,
        plot_top=TOP,
        plot_bottom=HEIGHT - BOTTOM,
        empty=not today and not typical,
    )
