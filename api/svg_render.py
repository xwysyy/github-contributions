"""贡献日历 SVG 的渲染辅助：Jinja2 模板渲染与带缓存头的响应。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import Response
from jinja2 import Environment, FileSystemLoader, select_autoescape


TEMPLATES_DIR = Path(__file__).with_name("templates")

TEMPLATE_ENV = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(enabled_extensions=("svg",)),
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_template(template_name: str, context: Dict[str, Any]) -> str:
    template = TEMPLATE_ENV.get_template(template_name)
    return template.render(**context)


def svg_response(svg: str, cache_seconds: Optional[int] = None) -> Response:
    headers = {"Content-Type": "image/svg+xml"}
    if cache_seconds is None:
        headers["Cache-Control"] = "no-cache"
    else:
        headers["Cache-Control"] = f"public, max-age={cache_seconds}"
    return Response(content=svg, media_type="image/svg+xml", headers=headers)
