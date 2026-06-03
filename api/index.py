"""GitHub 贡献日历 API：输出贡献数据 JSON 或可嵌入的 SVG 卡片。"""

from __future__ import annotations

from datetime import datetime, timedelta
from html.parser import HTMLParser
from typing import Dict, List, Optional

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .svg_render import render_template, svg_response


app = FastAPI(title="github-contributions")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


PROFILE_URL = "https://github.com/{user}"
CONTRIB_PARAMS = {"action": "show", "controller": "profiles", "tab": "contributions"}
BROWSER_HEADERS = {
    "Accept-Language": "en-US,en;q=0.9",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:99.0) "
        "Gecko/20100101 Firefox/99.0"
    ),
    "X-Requested-With": "XMLHttpRequest",
}
TIMEOUT = httpx.Timeout(10.0)


class _CalendarParser(HTMLParser):
    """按 id 把每天的 <td data-date> 与回指它的 <tool-tip> 贡献数配对。"""

    def __init__(self) -> None:
        super().__init__()
        self._date_of: Dict[str, str] = {}
        self._cell_order: List[str] = []
        self._count_of: Dict[str, int] = {}
        self._tip_target: Optional[str] = None
        self._tip_chunks: List[str] = []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "td" and "ContributionCalendar-day" in (attr.get("class") or ""):
            cell_id, day = attr.get("id"), attr.get("data-date")
            if cell_id and day:
                self._date_of[cell_id] = day
                self._cell_order.append(cell_id)
        elif tag == "tool-tip" and attr.get("for"):
            self._tip_target = attr["for"]
            self._tip_chunks = []

    def handle_data(self, data):
        if self._tip_target is not None:
            self._tip_chunks.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self._tip_target is not None:
            lead = "".join(self._tip_chunks).strip().split(" ", 1)[0].replace(",", "")
            self._count_of[self._tip_target] = int(lead) if lead.isdigit() else 0
            self._tip_target = None

    def to_days(self) -> List[Dict]:
        return [
            {"date": self._date_of[cid], "count": self._count_of.get(cid, 0)}
            for cid in self._cell_order
        ]


async def fetch_contributions(username: str) -> Dict:
    headers = {"Referer": f"https://github.com/{username}", **BROWSER_HEADERS}
    params = {**CONTRIB_PARAMS, "user_id": username}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.get(
                PROFILE_URL.format(user=username), params=params, headers=headers
            )
            resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(status_code=404, detail="User not found")
        raise HTTPException(status_code=502, detail="GitHub returned an error")
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not reach GitHub")

    parser = _CalendarParser()
    parser.feed(resp.text)
    days = parser.to_days()
    return {"total": sum(d["count"] for d in days), "contributions": days}


MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]
CELL_COLORS = ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]
TEXT_COLOR = "#767676"
CELL = 11
GAP = 2
STEP = CELL + GAP


def _bucket(count: int) -> int:
    if count == 0:
        return 0
    if count <= 3:
        return 1
    if count <= 6:
        return 2
    if count <= 9:
        return 3
    return 4


def _sun_offset(d) -> int:
    return (d.weekday() + 1) % 7


def _tooltip(count: int, d) -> str:
    date_str = f"{d:%b} {d.day}, {d:%Y}"
    if count == 0:
        return f"No contributions on {date_str}"
    noun = "contribution" if count == 1 else "contributions"
    return f"{count} {noun} on {date_str}"


def _build_layout(contributions: List[Dict]) -> Dict:
    if not contributions:
        return {
            "weeks": 0,
            "cells": [],
            "month_labels": [],
            "grid_width": 0,
            "grid_height": 7 * STEP - GAP,
        }

    parsed = sorted(
        (
            (datetime.strptime(c["date"], "%Y-%m-%d").date(), c["count"])
            for c in contributions
        ),
        key=lambda x: x[0],
    )

    first_date = parsed[0][0]
    last_date = parsed[-1][0]
    grid_start = first_date - timedelta(days=_sun_offset(first_date))
    total_days = (last_date - grid_start).days + 1
    weeks = (total_days + 6) // 7

    counts_map = {d: c for d, c in parsed}

    cells = []
    for i in range(total_days):
        d = grid_start + timedelta(days=i)
        count = counts_map.get(d, 0)
        cells.append({
            "x": (i // 7) * STEP,
            "y": (i % 7) * STEP,
            "color": CELL_COLORS[_bucket(count)],
            "tooltip": _tooltip(count, d),
        })

    month_labels = []
    prev_month = None
    for w in range(weeks):
        ws = grid_start + timedelta(days=w * 7)
        if ws.month != prev_month:
            month_labels.append({"x": w * STEP, "name": MONTH_NAMES[ws.month - 1]})
            prev_month = ws.month

    return {
        "weeks": weeks,
        "cells": cells,
        "month_labels": month_labels,
        "grid_width": weeks * STEP - GAP,
        "grid_height": 7 * STEP - GAP,
    }


@app.get("/health")
async def health() -> Dict:
    return {"ok": True}


@app.get("/{username}/svg")
async def contributions_svg(
    username: str,
    cache_seconds: Optional[int] = Query(None, ge=0, le=86400),
):
    data = await fetch_contributions(username)
    layout = _build_layout(data["contributions"])

    shadow_margin = 10
    card_padding = 22
    month_h = 14
    day_label_w = 30

    card_x = shadow_margin
    card_y = shadow_margin
    content_x = card_x + card_padding
    content_y = card_y + card_padding

    card_width = card_padding * 2 + day_label_w + layout["grid_width"]
    card_height = card_padding * 2 + month_h + layout["grid_height"]
    svg_width = card_width + shadow_margin * 2
    svg_height = card_height + shadow_margin * 2

    context = {
        "width": svg_width,
        "height": svg_height,
        "card_x": card_x,
        "card_y": card_y,
        "card_width": card_width,
        "card_height": card_height,
        "content_x": content_x,
        "month_y": content_y + 10,
        "grid_x": content_x + day_label_w,
        "grid_y": content_y + month_h,
        "step": STEP,
        "cells": layout["cells"],
        "month_labels": layout["month_labels"],
        "text_color": TEXT_COLOR,
    }

    svg = render_template("calendar.svg", context)
    return svg_response(svg, cache_seconds)


@app.get("/{username}")
async def contributions_json(username: str) -> Dict:
    return await fetch_contributions(username)
