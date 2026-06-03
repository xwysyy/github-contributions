# GitHub Contributions

[English](README.md) | 中文

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Vercel](https://img.shields.io/badge/Vercel-deploy-000000?logo=vercel)](https://vercel.com/)

把任意 GitHub 用户的贡献日历做成一张可直接嵌入的 SVG 卡片，也能取原始 JSON 数据。不需要 token，数据来自 GitHub 的公开主页。

## 效果

![xwysyy 的 GitHub 贡献日历](assets/xwysyy.svg)

嵌入到你自己的 Markdown 或网页：

```markdown
![](https://<your-deployment>.vercel.app/<username>/svg)
```

> 部署后把 `<your-deployment>` 换成你的域名、`<username>` 换成目标用户名即可。

## 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/{username}/svg` | 贡献日历 SVG 卡片，可嵌入 Markdown / 网页 |
| `GET` | `/{username}` | 贡献数据 JSON：`{ total, contributions: [{date, count}] }` |
| `GET` | `/health` | 健康检查 |

`/{username}/svg` 接受可选查询参数 `cache_seconds`（0–86400），用于设置响应的 `Cache-Control` 缓存时长。

JSON 返回示例：

```json
{
  "total": 1234,
  "contributions": [
    { "date": "2025-06-01", "count": 6 },
    { "date": "2025-06-02", "count": 0 }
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

仓库自带 `vercel.json`，会把所有请求重写到 Python 函数入口 `api/index.py`。把仓库导入 Vercel 即可，无需额外配置。

## 致谢

数据接口的思路来自 [hexo-github-calendar](https://github.com/Zfour/hexo-github-calendar) 与 [python_github_calendar_api](https://github.com/Zfour/python_github_calendar_api) 等社区项目，在此致谢。
