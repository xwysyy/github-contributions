"""Serve GitHub contribution calendars as JSON and SVG."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from html.parser import HTMLParser
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from httpx import AsyncClient
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.svg_render import Contribution, Theme, render_calendar

USERNAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")
TOOLTIP_COUNT = re.compile(r"(No|[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+) contributions?\b")
MAX_BODY_BYTES = 2 * 1024 * 1024
DEFAULT_CACHE_SECONDS = 3600

Year = Annotated[int | None, Query(ge=2008, le=2100)]
CacheSeconds = Annotated[int | None, Query(ge=0, le=86400)]


class CalendarParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.cells: list[tuple[str, date, int]] = []
        self.tooltips: dict[str, str] = {}
        self.tip_target: str | None = None
        self.tip_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "td":
            attr = dict(attrs)
            if "ContributionCalendar-day" not in (attr.get("class") or "").split():
                return
            cell_id = attr.get("id")
            raw_date = attr.get("data-date")
            raw_level = attr.get("data-level")
            if not cell_id or not raw_date or raw_level is None:
                raise ValueError("Incomplete calendar cell")
            day = date.fromisoformat(raw_date)
            if day.isoformat() != raw_date:
                raise ValueError("Invalid calendar date")
            self.cells.append((cell_id, day, min(4, max(0, int(raw_level)))))
        elif tag == "tool-tip":
            self.tip_target = dict(attrs).get("for")
            self.tip_text = []

    def handle_data(self, data: str) -> None:
        if self.tip_target:
            self.tip_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "tool-tip" and self.tip_target:
            self.tooltips[self.tip_target] = " ".join("".join(self.tip_text).split())
            self.tip_target = None

    def contributions(self) -> list[Contribution]:
        if not self.cells:
            raise ValueError("Calendar has no cells")
        days: dict[date, Contribution] = {}
        for cell_id, day, level in self.cells:
            match = TOOLTIP_COUNT.match(self.tooltips.get(cell_id, ""))
            if not match:
                raise ValueError("Missing or invalid contribution tooltip")
            raw_count = match[1]
            count = 0 if raw_count == "No" else int(raw_count.replace(",", ""))
            days[day] = {"date": day, "count": count, "level": level}
        return [days[day] for day in sorted(days)]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with AsyncClient(
        timeout=10.0,
        follow_redirects=False,
        headers={
            "Accept": "text/html",
            "Accept-Encoding": "identity",
            "Accept-Language": "en-US",
            "User-Agent": "github-contributions",
        },
    ) as client:
        app.state.github_client = client
        yield


app = FastAPI(title="github-contributions", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "HEAD"], allow_headers=["*"]
)


@app.exception_handler(StarletteHTTPException)
@app.exception_handler(RequestValidationError)
async def uncached_error(
    request: Request, exc: StarletteHTTPException | RequestValidationError
) -> Response:
    if isinstance(exc, RequestValidationError):
        response = await request_validation_exception_handler(request, exc)
    else:
        response = await http_exception_handler(request, exc)
    response.headers["Cache-Control"] = "no-store"
    return response


async def fetch_contributions(
    client: AsyncClient, username: str, year: int | None
) -> list[Contribution]:
    params = {"from": f"{year}-01-01", "to": f"{year}-12-31"} if year is not None else None
    try:
        async with client.stream(
            "GET", f"https://github.com/users/{username}/contributions", params=params
        ) as response:
            if response.status_code == 404:
                raise HTTPException(status_code=404, detail="User not found")
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").partition(";")[0]
            if content_type.strip().lower() != "text/html":
                raise HTTPException(status_code=502, detail="GitHub returned an invalid calendar")
            body = bytearray()
            async for chunk in response.aiter_bytes():
                if len(body) + len(chunk) > MAX_BODY_BYTES:
                    raise HTTPException(status_code=502, detail="GitHub calendar is too large")
                body.extend(chunk)
            encoding = response.encoding or "utf-8"
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="GitHub request timed out") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail="GitHub returned an error") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Could not reach GitHub") from exc

    parser = CalendarParser()
    try:
        parser.feed(body.decode(encoding))
        parser.close()
        return parser.contributions()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="GitHub returned an invalid calendar") from exc


async def validate_username(username: str) -> str:
    if not USERNAME.fullmatch(username):
        raise HTTPException(status_code=404, detail="User not found")
    return username


Username = Annotated[str, Depends(validate_username)]


def cache_control(cache_seconds: int | None) -> str:
    if cache_seconds == 0:
        return "no-cache"
    seconds = DEFAULT_CACHE_SECONDS if cache_seconds is None else cache_seconds
    return f"public, max-age={seconds}"


@app.get("/")
async def root():
    return {"service": "github-contributions", "endpoints": ["/{username}", "/{username}/svg", "/health"]}


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/{username}/svg")
@app.head("/{username}/svg")
async def contributions_svg(
    request: Request,
    username: Username,
    year: Year = None,
    theme: Theme = "light",
    cache_seconds: CacheSeconds = None,
) -> Response:
    days = await fetch_contributions(request.app.state.github_client, username, year)
    response = Response(
        render_calendar(days, theme),
        media_type="image/svg+xml",
        headers={"Cache-Control": cache_control(cache_seconds)},
    )
    if request.method == "HEAD":
        response.body = b""
    return response


@app.get("/{username}")
async def contributions_json(
    request: Request, username: Username, year: Year = None, cache_seconds: CacheSeconds = None
) -> JSONResponse:
    days = await fetch_contributions(request.app.state.github_client, username, year)
    data = {"total": sum(day["count"] for day in days), "contributions": days}
    return JSONResponse(jsonable_encoder(data), headers={"Cache-Control": cache_control(cache_seconds)})
