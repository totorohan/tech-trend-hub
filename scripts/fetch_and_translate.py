import html
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
import feedparser

# 读取并自动清洗环境变量
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().strip("[]()").rstrip("/")
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-3.5-flash-lite").strip()
FEISHU_WEBHOOK = os.getenv("FEISHU_WEBHOOK", "").strip().strip("[]()")

# 你的 GitHub Pages 站点根地址
SITE_BASE_URL = "https://totorohan.github.io/tech-trend-hub"

# 控量设置：每个源每天最多 2 条，全站每天最多 8 条
MAX_PER_FEED = 2
MAX_TOTAL_PER_DAY = 8
MAX_ARTICLE_AGE_DAYS = 7

OUTPUT_MD_DIR = Path("articles/auto")
OUTPUT_HTML_DIR = Path("articles/html")
OUTPUT_MD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_HTML_DIR.mkdir(parents=True, exist_ok=True)
HISTORY_FILE = Path("scripts/seen_urls.json")


def load_seen_urls():
    if HISTORY_FILE.exists():
        return set(json.loads(HISTORY_FILE.read_text(encoding="utf-8")))
    return set()


def save_seen_urls(seen):
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(sorted(list(seen)), ensure_ascii=False, indent=2), encoding="utf-8")


def slugify(text):
    text = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fa5]+", "-", text.lower()).strip("-")
    return text[:60] if text else f"post-{int(time.time())}"


def matches_keywords(title, summary, keywords, exclude_keywords):
    combined = f"{title} {summary}".lower()
    # 第一道漏斗：命中黑名单排除词直接丢弃
    if any(ex.lower() in combined for ex in exclude_keywords):
        return False
    # 必须命中至少一个关注关键词
    return any(kw.lower() in combined for kw in keywords)


def call_llm_news_summary(title, summary, source_name):
    """返回 {"title": "中文标题", "content": "中文新闻正文", "skip": False}"""
    if not OPENAI_API_KEY:
        return {"title": title, "content": summary, "skip": False}

    prompt = f"""你是一位科技与产业新闻编辑。请评估并整理以下行业资讯为简洁的中文新闻快讯。

来源：{source_name}
原始标题：{title}
原始摘要：{summary}

要求：
1. 只输出一个合法的 JSON 对象，不要包含任何 Markdown 代码块标记（如 ```json）或多余解释。
2. JSON 必须包含三个字段：
  - "skip": 布尔值。如果该新闻属于纯粹的股价波动、涨跌停播报、广告软文、播客/活动预告、招聘、无关诉讼，或没有实质业务/技术/财报/产品信息的公关通稿，则设为 true；如果对数据中心、光通信、AI 基础设施、供应链或友商财报/产品有实质参考价值，则设为 false。
  - "title": 准确、简洁的中文新闻标题（若为中文则保持精炼）。
  - "content": 100~200字的中文新闻正文，只陈述客观新闻事实，不要加点评、视角或话术。
"""
    payload = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2
    }
    req = urllib.request.Request(
        f"{OPENAI_BASE_URL}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {OPENAI_API_KEY}"
        },
        method="POST"
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                raw = data["choices"][0]["message"]["content"].strip()
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()
                try:
                    parsed = json.loads(raw)
                    return {
                        "skip": bool(parsed.get("skip", False)),
                        "title": str(parsed.get("title", title)).strip(),
                        "content": str(parsed.get("content", summary)).strip()
                    }
                except json.JSONDecodeError:
                    return {"skip": False, "title": title, "content": raw}
        except urllib.error.HTTPError as e:
            err_text = e.read().decode("utf-8", errors="ignore")
            print(f"第 {attempt + 1} 次请求失败 (HTTP {e.code}): {err_text[:200]}")
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                wait_sec = (attempt + 1) * 10
                print(f"服务器繁忙，等待 {wait_sec} 秒后自动重试...")
                time.sleep(wait_sec)
                continue
            raise


def generate_html_digest(today, items):
    """生成当天的新闻卡片 HTML 日报文件"""
    cards_html = []
    for item in items:
        safe_title = html.escape(item["cn_title"])
        safe_content = html.escape(item["cn_content"]).replace("\n", "<br>")
        safe_source = html.escape(item["source"])
        safe_link = html.escape(item["link"], quote=True)
        cards_html.append(f"""
        <article class="card">
            <div class="meta">{safe_source}</div>
            <h2><a href="{safe_link}" target="_blank" rel="noopener">{safe_title}</a></h2>
            <p>{safe_content}</p>
            <a class="read-more" href="{safe_link}" target="_blank" rel="noopener">阅读原文 →</a>
        </article>""")

    page_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>每日行业新闻速递 - {today}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", sans-serif;
            background: #f5f7fa;
            color: #1f2937;
            margin: 0;
            padding: 24px 16px;
            line-height: 1.65;
        }}
        .container {{ max-width: 760px; margin: 0 auto; }}
        .nav {{ margin-bottom: 16px; }}
        .nav a {{ font-size: 14px; color: #2563eb; text-decoration: none; }}
        header {{ margin-bottom: 24px; border-bottom: 2px solid #e5e7eb; padding-bottom: 12px; }}
        header h1 {{ font-size: 24px; margin: 0 0 6px 0; color: #111827; }}
        header .date {{ font-size: 14px; color: #6b7280; }}
        .card {{
            background: #ffffff;
            border-radius: 10px;
            padding: 20px 24px;
            margin-bottom: 16px;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
        }}
        .meta {{ font-size: 12px; color: #2563eb; font-weight: 600; margin-bottom: 6px; }}
        .card h2 {{ font-size: 18px; margin: 0 0 10px 0; }}
        .card h2 a {{ color: #111827; text-decoration: none; }}
        .card h2 a:hover {{ color: #2563eb; }}
        .card p {{ font-size: 15px; color: #374151; margin: 0 0 12px 0; }}
        .read-more {{ font-size: 13px; color: #2563eb; text-decoration: none; font-weight: 500; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="nav"><a href="../../index.html">← 返回历史日报目录</a></div>
        <header>
            <h1>每日行业新闻速递</h1>
            <div class="date">{today} · 共 {len(items)} 条新资讯</div>
        </header>
        {''.join(cards_html)}
    </div>
</body>
</html>"""
    html_path = OUTPUT_HTML_DIR / f"{today}.html"
    html_path.write_text(page_html, encoding="utf-8")
    return html_path


def generate_index_page():
    """扫描所有历史 HTML 日报，自动生成根目录总导航 index.html"""
    html_files = sorted(OUTPUT_HTML_DIR.glob("*.html"), reverse=True)
    list_items = []
    for f in html_files:
        date_str = f.stem
        list_items.append(
            f'<a class="item" href="articles/html/{f.name}">'
            f'<span class="date">{date_str}</span>'
            f'<span class="arrow">查看当日新闻 →</span>'
            f'</a>'
        )
    content = "\n".join(list_items) if list_items else '<p class="empty">暂无日报记录，运行抓取脚本后将自动生成。</p>'

    index_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>行业新闻速递归档</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", sans-serif;
            background: #f5f7fa;
            color: #1f2937;
            margin: 0;
            padding: 32px 16px;
        }}
        .container {{ max-width: 680px; margin: 0 auto; }}
        header {{ margin-bottom: 24px; }}
        header h1 {{ font-size: 26px; margin: 0 0 8px 0; color: #111827; }}
        header p {{ font-size: 14px; color: #6b7280; margin: 0; }}
        .item {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            background: #ffffff;
            padding: 16px 20px;
            border-radius: 10px;
            margin-bottom: 12px;
            text-decoration: none;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
            transition: transform 0.15s ease;
        }}
        .item:hover {{ transform: translateY(-1px); }}
        .date {{ font-size: 16px; font-weight: 600; color: #111827; }}
        .arrow {{ font-size: 14px; color: #2563eb; }}
        .empty {{ color: #6b7280; font-size: 14px; }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>📡 行业新闻速递归档</h1>
            <p>AI 与数据中心基础设施前沿资讯 · 每日自动更新</p>
        </header>
        {content}
    </div>
</body>
</html>"""
    Path("index.html").write_text(index_html, encoding="utf-8")


def send_feishu_notification(items, today):
    if not FEISHU_WEBHOOK or not items:
        return
    elements = []
    for idx, item in enumerate(items, 1):
        elements.append({
            "tag": "markdown",
            "content": (
                f"**{idx}. {item['cn_title']}**\n"
                f"{item['cn_content']}\n"
                f"*{item['source']}* · [查看原文]({item['link']})"
            )
        })
        elements.append({"tag": "hr"})

    elements.append({
        "tag": "markdown",
        "content": f"🌐 [打开网站首页]({SITE_BASE_URL}/)"
    })

    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"📰 每日行业新闻 ({today})"},
                "template": "blue"
            },
            "elements": elements
        }
    }
    req = urllib.request.Request(
        FEISHU_WEBHOOK,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    urllib.request.urlopen(req, timeout=20)


def main():
    config = json.loads(Path("sources.json").read_text(encoding="utf-8"))
    keywords = config["keywords"]
    exclude_keywords = config.get("exclude_keywords", [])
    feeds = config["feeds"]
    seen = load_seen_urls()
    new_items = []
    now_utc = datetime.now(timezone.utc)
    today = now_utc.strftime("%Y-%m-%d")

    for feed_info in feeds:
        if len(new_items) >= MAX_TOTAL_PER_DAY:
            print(f"已达到每日总上限 {MAX_TOTAL_PER_DAY} 条，停止继续抓取。")
            break

        print(f"正在抓取: {feed_info['name']} ...")
        parsed = feedparser.parse(feed_info["url"])
        count = 0
        for entry in parsed.entries:
            if count >= MAX_PER_FEED or len(new_items) >= MAX_TOTAL_PER_DAY:
                break
            link = entry.get("link", "")
            if not link or link in seen:
                continue

            # 过滤超过 7 天的旧资讯
            time_struct = entry.get("published_parsed") or entry.get("updated_parsed")
            if time_struct:
                pub_dt = datetime(*time_struct[:6], tzinfo=timezone.utc)
                if now_utc - pub_dt > timedelta(days=MAX_ARTICLE_AGE_DAYS):
                    continue

            title = entry.get("title", "")
            summary = re.sub(r"<[^>]+>", "", entry.get("summary", entry.get("description", ""))).strip()
            if not matches_keywords(title, summary, keywords, exclude_keywords):
                continue

            print(f"命中关键词: {title}")
            news = call_llm_news_summary(title, summary, feed_info["name"])
            seen.add(link)

            if news.get("skip"):
                print(f"AI 判定为杂讯，已跳过: {title}")
                continue

            cn_title = news["title"]
            cn_content = news["content"]
            category = feed_info.get("category", "数据中心")
            filename = f"{today}-{slugify(title)}.md"
            md_content = f"""---
title: "{cn_title.replace('"', "'")}"
date: "{today}"
source: "{feed_info['name']}"
category: "{category}"
original_url: "{link}"
---

# {cn_title}

{cn_content}

[阅读原文]({link})
"""
            (OUTPUT_MD_DIR / filename).write_text(md_content, encoding="utf-8")
            new_items.append({
                "cn_title": cn_title,
                "cn_content": cn_content,
                "source": feed_info["name"],
                "link": link
            })
            count += 1

    save_seen_urls(seen)
    if new_items:
        html_file = generate_html_digest(today, new_items)
        generate_index_page()
        send_feishu_notification(new_items, today)
        print(f"共新增 {len(new_items)} 条新闻，已生成 {html_file} 并更新 index.html、推送飞书。")
    else:
        print("今日无符合条件的新文章。")


if __name__ == "__main__":
    main()
