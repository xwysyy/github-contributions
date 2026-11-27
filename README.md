# GitHub Contributions

English | [中文](README_zh.md)

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Vercel](https://img.shields.io/badge/Vercel-deploy-000000?logo=vercel)](https://vercel.com/)

Get a GitHub user's public contribution calendar as an embeddable SVG or as JSON. The service reads the calendar directly from GitHub without a token.

## Preview

![GitHub contributions of xwysyy](assets/xwysyy.svg)

Embed a card in Markdown using your deployment domain and the GitHub username.

```markdown
![GitHub contributions of octocat](https://your-deployment.vercel.app/octocat/svg)
```

Use `<picture>` in a GitHub README to match the reader's theme.

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://your-deployment.vercel.app/octocat/svg?theme=dark">
  <img src="https://your-deployment.vercel.app/octocat/svg?theme=light" alt="GitHub contributions of octocat">
</picture>
```

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Service name and endpoint list |
| `GET` | `/{username}` | Daily contributions and their total as JSON |
| `GET`, `HEAD` | `/{username}/svg` | Contribution calendar as an SVG card |
| `GET` | `/health` | Health check |

Both contribution endpoints accept `year` from `2008` to `2100` to request a calendar year. Omit it to use GitHub's default rolling calendar.

Both also accept `cache_seconds` from `0` to `86400`. The default is `Cache-Control: public, max-age=3600`. Set `cache_seconds=0` for `no-cache` or a positive value to set `max-age` in seconds.

The SVG endpoint accepts `theme=light` (default), `theme=dark`, or `theme=auto` to follow the viewer's color scheme.

In the JSON response, `level` is GitHub's activity level from `0` to `4`, and `total` is the sum of the daily counts.

```json
{
  "total": 6,
  "contributions": [
    { "date": "2025-06-01", "count": 6, "level": 2 },
    { "date": "2025-06-02", "count": 0, "level": 0 }
  ]
}
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.index:app --reload --port 8000

# try it
curl http://localhost:8000/torvalds
```

## Deploy to Vercel

Import the repository into Vercel. `vercel.json` routes requests to the Python entry point `api/index.py`. Vercel's Python 3.12 runtime meets the project's Python 3.11 minimum. [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python)

## Credits

The data interface takes inspiration from community projects such as [hexo-github-calendar](https://github.com/Zfour/hexo-github-calendar) and [python_github_calendar_api](https://github.com/Zfour/python_github_calendar_api). Thanks to them.
