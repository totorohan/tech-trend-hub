import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import feedparser

# 读取并自动清洗环境变量（避免多复制空格、换行或方括号）
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().strip("[]()").rstrip("/")
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-3.5-flash-lite").strip()
FEISHU_WEBHOOK = os.getenv("FEISHU_WEBHOOK", "").strip().strip("[]()")

OUTPUT_DIR = Path("articles/auto")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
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


def matches_keywords(title, summary, keywords):
    # 自动跳过 Sponsored 软文广告
    if title.strip().lower().startswith("sponsored:"):
        return False
    combined = f"{title} {summary}".lower()
    return any(kw.lower() in combined for kw in keywords)


def call_llm_translate_and_summarize(title, summary, link, source_name):
    if not OPENAI_API_KEY:
        return f"### {title}\n\n（未配置 LLM API Key，仅保留原文摘要）\n\n{summary}"

    prompt = f"""你是一位资深电子制造产品经理兼大客户业务专家。请将以下英文行业资讯翻译为中文，并提炼成适合内部团队学习的《3分钟技术速递》。

来源：{source_name}
英文标题：{title}
英文摘要：{summary}
原文链接：{link}

请严格按以下 Markdown 结构输出（语言精炼硬核，不要废话）：
1. **中文标题**：简洁专业
2. **核心译文摘要**：将原文核心事实准确翻译成中文（120-200字）
3. **制造与工程视角**：分析该趋势对 PCBA/高速互联、光模块(CPO/NPO)、液冷或 L10/L11 整机柜交付意味着什么
4. **业务沟通弹药**：给业务员 1-2 句可以直接拿去和客户沟通的话术或切入点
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
        with urllib.request.urlopen(req, timeout=60) as resp:
          data = json.loads(resp.read().decode("utf-8"))
          return data["choices"][0]["message"]["content"].strip()
      except urllib.error.HTTPError as e:
        err_text = e.read().decode("utf-8", errors="ignore")
        print(
            f"第 {attempt + 1} 次请求失败 (HTTP {e.code}): {err_text[:200]}"
        )
        if e.code in (429, 500, 502, 503, 504) and attempt < 2:
          wait_sec = (attempt + 1) * 10
          print(f"服务器繁忙，等待 {wait_sec} 秒后自动重试...")
          time.sleep(wait_sec)
          continue
        raise


def send_feishu_notification(items):
    if not FEISHU_WEBHOOK or not items:
        return
    elements = []
    for idx, item in enumerate(items, 1):
        elements.append({
            "tag": "markdown",
            "content": (
                f"**{idx}. [{item['source']}]**\n"
                f"{item['content']}\n\n"
                f"🔗 [点击查看原文]({item['link']})"
            )
        })
        if idx < len(items):
            elements.append({"tag": "hr"})

    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"📡 每日行业情报 ({datetime.now().strftime('%Y-%m-%d')})"},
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
    feeds = config["feeds"]
    seen = load_seen_urls()
    new_items = []
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for feed_info in feeds:
        print(f"正在抓取: {feed_info['name']} ...")
        parsed = feedparser.parse(feed_info["url"])
        count = 0
        for entry in parsed.entries:
            if count >= 3:
                break
            link = entry.get("link", "")
            if not link or link in seen:
                continue
            title = entry.get("title", "")
            summary = re.sub(r"<[^>]+>", "", entry.get("summary", entry.get("description", ""))).strip()
            if not matches_keywords(title, summary, keywords):
                continue

            print(f"命中关键词: {title}")
            translated_md = call_llm_translate_and_summarize(title, summary, link, feed_info["name"])
            filename = f"{today}-{slugify(title)}.md"
            md_content = f"""---
title: "{title.replace('"', "'")}"
date: "{today}"
source: "{feed_info['name']}"
category: "{feed_info['category']}"
original_url: "{link}"
---

{translated_md}

---
> 原文链接：[{link}]({link})
"""
            (OUTPUT_DIR / filename).write_text(md_content, encoding="utf-8")
            seen.add(link)
            new_items.append({
                "title": title,
                "source": feed_info["name"],
                "link": link,
                "content": translated_md
            })
            count += 1

    save_seen_urls(seen)
    if new_items:
        send_feishu_notification(new_items)
        print(f"共新增 {len(new_items)} 篇文章并已推送飞书中文卡片。")
    else:
        print("今日无符合关键词的新文章。")


if __name__ == "__main__":
    main()
