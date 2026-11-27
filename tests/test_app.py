from functools import partial
from xml.etree import ElementTree

import httpx
import pytest
from fastapi.testclient import TestClient

from api import index


def calendar_html(*days):
    cells = []
    tooltips = []
    for number, (day, level, tooltip) in enumerate(days):
        cells.append(
            f'<td class="ContributionCalendar-day muted" id="day-{number}" '
            f'data-date="{day}" data-level="{level}"></td>'
        )
        if tooltip is not None:
            tooltips.append(f'<tool-tip for="day-{number}">{tooltip}</tool-tip>')
    return f'<table><tr>{"".join(cells)}</tr></table>{"".join(tooltips)}'


CALENDAR = calendar_html(
    ("2025-02-24", 3, "1,234 contributions on February 24th."),
    ("2025-03-10", 1, "2 contributions on March 10th."),
    ("2025-02-01", 0, "No contributions on February 1st."),
    ("2025-01-31", 4, "1 contribution on January 31st."),
    ("2025-02-02", 2, "5 contributions on February 2nd."),
    ("2025-03-01", 0, "No contributions on March 1st."),
    ("2025-02-01", 0, "No contributions on February 1st."),
)
SVG_NS = {"svg": "http://www.w3.org/2000/svg"}


def html_response(html=CALENDAR):
    return httpx.Response(200, text=html, headers={"Content-Type": "text/html; charset=utf-8"})


@pytest.fixture
def app_with_upstream(monkeypatch):
    def make_client(handler):
        monkeypatch.setattr(
            index, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(handler))
        )
        return TestClient(index.app)

    return make_client


def test_json_normalizes_calendar_and_forwards_year(app_with_upstream):
    requests = []

    def upstream(request):
        requests.append(request)
        return html_response()

    with app_with_upstream(upstream) as client:
        response = client.get("/Octo-cat", params={"year": 2025})
        assert response.status_code == 200
        assert response.json() == {
            "total": 1242,
            "contributions": [
                {"date": "2025-01-31", "count": 1, "level": 4},
                {"date": "2025-02-01", "count": 0, "level": 0},
                {"date": "2025-02-02", "count": 5, "level": 2},
                {"date": "2025-02-24", "count": 1234, "level": 3},
                {"date": "2025-03-01", "count": 0, "level": 0},
                {"date": "2025-03-10", "count": 2, "level": 1},
            ],
        }
        assert client.get("/Octo-cat/svg", params={"year": 2025}).status_code == 200
        assert client.get("/Octo-cat").status_code == 200

    assert len(requests) == 3
    for request in requests:
        assert request.url.scheme == "https"
        assert request.url.host == "github.com"
        assert request.url.path == "/users/Octo-cat/contributions"
    assert [dict(request.url.params) for request in requests] == [
        {"from": "2025-01-01", "to": "2025-12-31"},
        {"from": "2025-01-01", "to": "2025-12-31"},
        {},
    ]


def test_local_routes_and_invalid_usernames_do_not_call_github(app_with_upstream):
    def unexpected_request(request):
        pytest.fail(f"Unexpected upstream request to {request.url}")

    with app_with_upstream(unexpected_request) as client:
        assert client.get("/").json() == {
            "service": "github-contributions",
            "endpoints": ["/{username}", "/{username}/svg", "/health"],
        }
        assert client.get("/health").json() == {"ok": True}
        for path in ("/favicon.ico", "/robots.txt", "/-invalid/svg", "/invalid-", "/" + "a" * 40):
            response = client.get(path)
            assert response.status_code == 404
            assert response.headers["Cache-Control"] == "no-store"
        for path, params in (
            ("/valid", {"year": 2007}),
            ("/valid/svg", {"year": 2101}),
            ("/valid", {"cache_seconds": 86401}),
            ("/valid/svg", {"cache_seconds": -1}),
            ("/valid/svg", {"theme": "unknown"}),
        ):
            response = client.get(path, params=params)
            assert response.status_code == 422
            assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "upstream,status,detail",
    [
        (httpx.Response(404), 404, "User not found"),
        (httpx.ReadTimeout("timed out"), 504, "GitHub request timed out"),
        (httpx.ConnectError("unreachable"), 502, None),
        (httpx.Response(302, headers={"Location": "https://github.com"}), 502, None),
        (httpx.Response(200, text=CALENDAR, headers={"Content-Type": "text/plain"}), 502, None),
        (html_response("<html><p>No calendar</p></html>"), 502, None),
        (html_response(calendar_html(("2025-02-30", 1, "1 contribution"))), 502, None),
        (html_response(calendar_html(("2025-01-31", 1, None))), 502, None),
        (html_response(calendar_html(("2025-01-31", 1, "-1 contributions"))), 502, None),
    ],
)
def test_upstream_errors(app_with_upstream, upstream, status, detail):
    def send(request):
        if isinstance(upstream, httpx.HTTPError):
            raise upstream
        return upstream

    with app_with_upstream(send) as client:
        response = client.get("/valid-user")
    assert response.status_code == status
    assert response.headers["Cache-Control"] == "no-store"
    if detail:
        assert response.json() == {"detail": detail}


def test_svg_layout_uses_only_actual_days_and_month_positions(app_with_upstream):
    with app_with_upstream(lambda request: html_response()) as client:
        response = client.get("/valid-user/svg")
    assert response.status_code == 200
    svg = ElementTree.fromstring(response.content)
    cells = svg.findall(".//svg:rect[@class='day']", SVG_NS)
    assert len(cells) == 6
    positions = [(int(cell.attrib["x"]), int(cell.attrib["y"])) for cell in cells]
    step = positions[2][0]
    assert step > 0
    assert positions == [
        (0, 5 * step), (0, 6 * step), (step, 0),
        (4 * step, step), (4 * step, 6 * step), (6 * step, step),
    ]
    labels = {
        label.text: int(label.attrib["x"])
        for label in svg.findall(".//svg:text", SVG_NS)
        if label.text in {"Jan", "Feb", "Mar"}
    }
    assert set(labels) in ({"Jan", "Mar"}, {"Feb", "Mar"})
    assert labels["Mar"] == 4 * step
    assert labels.get("Jan", labels.get("Feb")) == 0


def test_svg_themes_use_github_level_colors(app_with_upstream):
    with app_with_upstream(lambda request: html_response()) as client:
        light = client.get("/valid-user/svg").text
        assert light == client.get("/valid-user/svg", params={"theme": "light"}).text
        dark = client.get("/valid-user/svg", params={"theme": "dark"}).text
        auto = client.get("/valid-user/svg", params={"theme": "auto"}).text

    for markup, expected in (
        (light, ["#216e39", "#ebedf0", "#40c463", "#30a14e", "#ebedf0", "#9be9a8"]),
        (dark, ["#39d353", "#161b22", "#006d32", "#26a641", "#161b22", "#0e4429"]),
    ):
        svg = ElementTree.fromstring(markup)
        cells = svg.findall(".//svg:rect[@class='day']", SVG_NS)
        assert [cell.attrib["fill"] for cell in cells] == expected
    assert "@media (prefers-color-scheme: dark)" in auto
    assert "#216e39" in auto and "#39d353" in auto


@pytest.mark.parametrize(
    "method,path", [("GET", "/valid-user"), ("GET", "/valid-user/svg"), ("HEAD", "/valid-user/svg")]
)
def test_cache_control_and_svg_head(app_with_upstream, method, path):
    with app_with_upstream(lambda request: html_response()) as client:
        for params, expected in (
            ({}, "public, max-age=3600"),
            ({"cache_seconds": 0}, "no-cache"),
            ({"cache_seconds": 42}, "public, max-age=42"),
        ):
            response = client.request(method, path, params=params)
            assert response.status_code == 200
            assert response.headers["Cache-Control"] == expected
            if path.endswith("/svg"):
                assert response.headers["Content-Type"].startswith("image/svg+xml")
            if method == "HEAD":
                assert response.content == b""
