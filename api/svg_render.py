"""Render a normalized contribution calendar as an SVG card."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal, TypedDict

from jinja2 import Environment, FileSystemLoader


class Contribution(TypedDict):
    date: date
    count: int
    level: int


Theme = Literal["light", "dark", "auto"]

THEME_COLORS = {
    "light": {
        "background": "#ffffff",
        "border": "#d0d7de",
        "text": "#57606a",
        "levels": ("#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"),
    },
    "dark": {
        "background": "#0d1117",
        "border": "#30363d",
        "text": "#8b949e",
        "levels": ("#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"),
    },
}
MONTH_NAMES = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)
CELL = 11
STEP = CELL + 2
FONT_SIZE = 10
MONTH_LABEL_SPACE = 2 * STEP

TEMPLATE = Environment(
    loader=FileSystemLoader(Path(__file__).with_name("templates")),
    autoescape=True,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
).get_template("calendar.svg")


def render_calendar(contributions: list[Contribution], theme: Theme) -> str:
    """Render nonempty contributions sorted by date."""
    first_date = contributions[0]["date"]
    first_weekday = (first_date.weekday() + 1) % 7
    cells = []
    month_starts = []
    last_month = None

    for contribution in contributions:
        day = contribution["date"]
        week, weekday = divmod((day - first_date).days + first_weekday, 7)
        x = week * STEP
        month = (day.year, day.month)
        name = MONTH_NAMES[day.month - 1]
        if month != last_month:
            month_starts.append((x, name))
            last_month = month

        count = contribution["count"]
        if count == 0:
            label = "No contributions"
        else:
            noun = "contribution" if count == 1 else "contributions"
            label = f"{count} {noun}"
        tooltip = f"{label} on {name} {day.day}, {day.year}"
        cells.append((x, weekday * STEP, contribution["level"], tooltip))

    # A partial first month can share a column with the next month.
    if len(month_starts) > 1 and month_starts[1][0] < MONTH_LABEL_SPACE:
        month_starts.pop(0)
    month_labels = []
    for x, name in month_starts:
        if not month_labels or x - month_labels[-1][0] >= MONTH_LABEL_SPACE:
            month_labels.append((x, name))

    padding = 18
    grid_x = padding + 30
    grid_y = padding + FONT_SIZE + 6
    grid_width = cells[-1][0] + CELL
    label_width = month_labels[-1][0] + MONTH_LABEL_SPACE
    return TEMPLATE.render(
        width=grid_x + max(grid_width, label_width) + padding,
        height=grid_y + 6 * STEP + CELL + padding,
        padding=padding,
        grid_x=grid_x,
        grid_y=grid_y,
        month_y=padding + FONT_SIZE,
        font_size=FONT_SIZE,
        cell_size=CELL,
        step=STEP,
        cells=cells,
        month_labels=month_labels,
        weekday_labels=((1, "Mon"), (3, "Wed"), (5, "Fri")),
        colors=THEME_COLORS["light" if theme == "auto" else theme],
        dark=THEME_COLORS["dark"] if theme == "auto" else None,
    )
