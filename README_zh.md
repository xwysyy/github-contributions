# GitHub Contributions

[English](README.md) | 中文

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Vercel](https://img.shields.io/badge/Vercel-deploy-000000?logo=vercel)](https://vercel.com/)

获取 GitHub 用户的公开贡献日历，可返回用于嵌入的 SVG 卡片或 JSON 数据。服务直接从 GitHub 读取日历，无需令牌。

## 效果

![xwysyy 的 GitHub 贡献日历](assets/xwysyy.svg)

将下面的域名和 `octocat` 换成你的部署域名和目标用户名，即可在 Markdown 中嵌入卡片。

```markdown
![octocat 的 GitHub 贡献日历](https://your-deployment.vercel.app/octocat/svg)
```

在 GitHub README 中，可以用 `<picture>` 为读者的明暗主题分别指定图片。

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://your-deployment.vercel.app/octocat/svg?theme=dark">
  <img src="https://your-deployment.vercel.app/octocat/svg?theme=light" alt="octocat 的 GitHub 贡献日历">
</picture>
```

## 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/` | 服务名称和接口列表 |
| `GET` | `/{username}` | 返回每日贡献和总数的 JSON |
| `GET`、`HEAD` | `/{username}/svg` | 贡献日历 SVG 卡片 |
| `GET` | `/health` | 健康检查 |

两个贡献接口均可用 `year` 查询指定年份，取值为 `2008` 至 `2100`。省略时使用 GitHub 默认的滚动日期范围。

两个接口也都支持 `cache_seconds`，取值为 `0` 至 `86400`。默认响应头为 `Cache-Control: public, max-age=3600`。设为 `0` 时返回 `no-cache`，正数则指定 `max-age` 的秒数。

SVG 接口支持 `theme=light`（默认）和 `theme=dark`，也可用 `theme=auto` 跟随读者的配色偏好。

JSON 中的 `level` 是 GitHub 提供的贡献等级，取值为 `0` 至 `4`。`total` 是每日贡献数的总和。

```json
{
  "total": 6,
  "contributions": [
    { "date": "2025-06-01", "count": 6, "level": 2 },
    { "date": "2025-06-02", "count": 0, "level": 0 }
  ]
}
```

## 本地运行

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.index:app --reload --port 8000

# 试一下
curl http://localhost:8000/torvalds
```

## 部署到 Vercel

将仓库导入 Vercel。`vercel.json` 会将请求转到 Python 入口 `api/index.py`。项目需要 Python 3.11 或更新版本，Vercel 的 Python 3.12 运行时满足要求。[Vercel Python 运行时](https://vercel.com/docs/functions/runtimes/python)

## 致谢

数据接口的思路来自 [hexo-github-calendar](https://github.com/Zfour/hexo-github-calendar) 与 [python_github_calendar_api](https://github.com/Zfour/python_github_calendar_api) 等社区项目，在此致谢。
