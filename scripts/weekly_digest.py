import json
import os
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

# 复用与 fetch_and_translate.py 相同的环境变量
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().strip("[]()").rstrip("/")
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-3.5-flash-lite").strip()
FEISHU_WEBHOOK = os.getenv("FEISHU_WEBHOOK", "").strip().strip("[]()")

SITE_BASE_URL = "https://totorohan.github.io/tech-trend-hub"
ARTICLES_DIR = Path("articles/auto")
ARTICLES_DIR.mkdir(parents=True, exist_ok=True)


def parse_frontmatter(text):
    """简单解析 Markdown 头部 frontmatter 与正文"""
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, flags=re.DOTALL)
    if not match:
        return {}, text
    fm_raw, body = match.group(1), match.group(2).strip()
    fm = {}
    for line in fm_raw.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip('"').strip("'")
    return fm, body


def load_recent_articles(days=7):
    """读取最近 7 天内的每日快讯（自动跳过往期周报）"""
    now_utc = datetime.now(timezone.utc)
    cutoff_date = (now_utc - timedelta(days=days)).date()
    articles = []

    for md_file in sorted(ARTICLES_DIR.glob("*.md"), reverse=True):
        if "weekly-digest" in md_file.name:
            continue
        text = md_file.read_text(encoding="utf-8", errors="ignore")
        fm, body = parse_frontmatter(text)
        date_str = fm.get("date", "")
        try:
            art_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            continue
        if art_date < cutoff_date:
            continue

        # 去掉正文中的一级标题和“阅读原文”链接，保留纯摘要
        clean_body = re.sub(r"^#.*\n+", "", body).strip()
        clean_body = re.sub(r"[阅读原文]\(.*?\)", "", clean_body).strip()

        articles.append({
            "date": date_str,
            "source": fm.get("source", "行业资讯"),
            "category": fm.get("category", "数据中心"),
            "title": fm.get("title", md_file.stem),
            "content": clean_body,
            "url": fm.get("original_url", "")
        })
    return articles


def call_llm_weekly_digest(articles, start_date, end_date):
    if not OPENAI_API_KEY:
        raise ValueError("缺少 OPENAI_API_KEY 环境变量")

    items_text = []
    for i, a in enumerate(articles, 1):
        items_text.append(
            f"{i}. [{a['category']}] {a['title']}（{a['source']}，{a['date']}）\n   摘要：{a['content']}"
        )
    joined = "\n\n".join(items_text)

    prompt = f"""你是一位资深 AI 基础设施、数据中心与高速光互联行业分析师。
以下是过去一周（{start_date} 至 {end_date}）抓取的 {len(articles)} 条行业动态：

{joined}

请基于上述事实撰写一份精炼、高信息密度的《本周行业趋势观察》中文周报（Markdown 格式），要求：
1. 严格基于给定素材，不要编造未提及的数据或公司事件。
2. 结构包含以下 4 个二级标题板块（如果某一板块本周无素材，可简短注明“本周暂无重点新增动态”）：
   - ## 一、核心趋势总览（用 3 条 bullet 概括本周最值得关注的变化）
   - ## 二、云厂与数据中心建设
   - ## 三、液冷散热与光通信/CPO 进展
   - ## 四、友商动态与下周关注点
3. 直接输出 Markdown 正文，不要包含 ```markdown 代码块标记。
"""
    payload = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3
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
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                raw = data["choices"][0]["message"]["content"].strip()
                raw = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()
                return raw
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep((attempt + 1) * 10)
                continue
            raise


def send_feishu_weekly_card(title, digest_md, slug, article_count):
    if not FEISHU_WEBHOOK:
        return
    # 飞书卡片截取核心前 900 字做预览，引导点击网站看全文
    preview = digest_md[:900] + ("..." if len(digest_md) > 900 else "")
    post_url = f"{SITE_BASE_URL}/posts/{slug}/"

    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"📊 {title}"},
                "template": "purple"
            },
            "elements": [
                {
                    "tag": "markdown",
                    "content": f"本期基于过去 7 天 **{article_count}** 条动态自动提炼：\n\n{preview}"
                },
                {"tag": "hr"},
                {
                    "tag": "markdown",
                    "content": f"👉 [点击阅读完整周报]({post_url}) · 🌐 [返回 Tech Trend Hub]({SITE_BASE_URL}/)"
                }
            ]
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
    now_utc = datetime.now(timezone.utc)
    end_date = now_utc.strftime("%Y-%m-%d")
    start_date = (now_utc - timedelta(days=7)).strftime("%Y-%m-%d")

    articles = load_recent_articles(days=7)
    if not articles:
        print("过去 7 天无每日快讯，跳过本周综述生成。")
        return

    print(f"共读取到 {len(articles)} 篇近 7 天文章，正在生成每周综述...")
    digest_body = call_llm_weekly_digest(articles, start_date, end_date)

    title = f"本周 AI 与数据中心趋势观察（{start_date} ~ {end_date}）"
    slug = f"{end_date}-weekly-digest"
    md_path = ARTICLES_DIR / f"{slug}.md"

    md_content = f"""---
title: "{title}"
date: "{end_date}"
source: "每周深度综述"
category: "每周深度整合"
original_url: "{SITE_BASE_URL}/"
---

# {title}

> 本周报基于过去 7 天收录的 **{len(articles)}** 条行业资讯自动提炼生成。

{digest_body}
"""
    md_path.write_text(md_content, encoding="utf-8")
    def send_feishu_weekly_card(title, digest_md, slug, article_count):
    if not FEISHU_WEBHOOK:
        return
    post_url = f"{SITE_BASE_URL}/posts/{slug}/"

    # 按二级标题 "## " 拆分成独立区块，彻底去掉飞书不支持的 "##" 符号
    sections = re.split(r"\n?##\s+", digest_md.strip())
    elements = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": f"本期基于过去 7 天 **{article_count}** 条动态自动提炼，核心要点如下："
            }
        },
        {"tag": "hr"}
    ]

    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
        lines = sec.splitlines()
        heading = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
        # 限制单个板块长度避免卡片过长
        if len(body) > 450:
            body = body[:450].rsplit("\n", 1)[0] + "\n*（更多详情请点击下方按钮阅读完整周报）*"
        elements.append({
            "tag": "markdown",
            "content": f"**📌 {heading}**\n{body}"
        })
        elements.append({"tag": "hr"})

    elements.append({
        "tag": "action",
        "actions": [
            {
                "tag": "button",
                "text": {"tag": "plain_text", "content": "阅读完整周报"},
                "type": "primary",
                "url": post_url
            },
            {
                "tag": "button",
                "text": {"tag": "plain_text", "content": "打开网站首页"},
                "type": "default",
                "url": f"{SITE_BASE_URL}/"
            }
        ]
    })

    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"📊 {title}"},
                "template": "indigo"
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

if __name__ == "__main__":
    main()
