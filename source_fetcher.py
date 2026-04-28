"""海外ニュース公式YouTubeチャンネルから最新動画を取得し、Claudeでバズるネタを1本選定"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

import anthropic
from dotenv import load_dotenv

import config

load_dotenv(config.ROOT / ".env")


def _ytdlp_list_channel(channel_url: str, max_items: int = 12) -> list[dict]:
    """yt-dlp で channel の最新動画リストを取得"""
    cmd = [
        "yt-dlp",
        f"{channel_url}/videos",
        "--flat-playlist",
        "--playlist-end", str(max_items),
        "--print",
        "%(id)s\t%(title)s\t%(duration)s\t%(timestamp)s\t%(view_count)s",
        "--no-warnings", "--quiet",
    ]
    try:
        out = subprocess.check_output(
            cmd, stderr=subprocess.STDOUT, timeout=60, encoding="utf-8", errors="replace"
        )
    except Exception as e:
        print(f"  [warn] yt-dlp {channel_url}: {e}", file=sys.stderr)
        return []
    items = []
    for line in out.strip().splitlines():
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        vid, title, dur, ts, views = parts[:5]
        try:
            duration = int(float(dur)) if dur and dur != "NA" else None
        except Exception:
            duration = None
        try:
            timestamp = int(ts) if ts and ts != "NA" else None
            published_iso = datetime.fromtimestamp(
                timestamp, tz=timezone.utc
            ).isoformat() if timestamp else None
        except Exception:
            timestamp = None
            published_iso = None
        try:
            view_count = int(views) if views and views != "NA" else 0
        except Exception:
            view_count = 0
        items.append({
            "id": vid,
            "title": title.strip(),
            "duration_sec": duration,
            "published_ts": timestamp,
            "published_iso": published_iso,
            "view_count": view_count,
            "url": f"https://www.youtube.com/watch?v={vid}",
        })
    return items


def fetch_recent_clips(hours: int = 24) -> list[dict]:
    """全ソースチャンネルから最新動画を集める（ライブ・長尺は除外）"""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    items = []
    for source, url in config.SOURCE_CHANNELS.items():
        clips = _ytdlp_list_channel(url, max_items=config.MAX_PER_CHANNEL)
        for c in clips:
            # 期間フィルタ
            if c["published_ts"]:
                pub = datetime.fromtimestamp(c["published_ts"], tz=timezone.utc)
                if pub < cutoff:
                    continue
            # 尺フィルタ: 0=ライブ、長尺(20分超)は使いにくい
            d = c.get("duration_sec")
            if d is None or d == 0:
                continue  # ライブまたは未公開
            if d > 20 * 60:
                continue  # 20分超は除外
            if d < 30:
                continue  # 短すぎ（自動字幕が無い可能性）
            c["source"] = source
            items.append(c)
        time.sleep(0.5)
    return items


SCORE_PROMPT = """あなたはYouTube Shortsニュースチャンネル(日本人向け・海外ニュース翻訳)のプロデューサーです。
以下の海外ニュースクリップから、**日本人視聴者にバズる確率が最も高い1本** を選んでください。

【スコア基準(100点満点)】
- 日本人にとっての関心度 (25点): 日本に影響する/有名企業・人物/普段聞かない驚きの事実
- 数字インパクト (20点): 具体的な数字・規模・記録
- 感情訴求 (15点): 怒り・驚き・恐怖・希望・嫉妬
- 議論性 (10点): 賛否分かれる
- 速報性 (10点): 24時間以内
- 視覚化 (10点): 映像で伝わる
- 短尺性 (10点): 30秒に要約しやすい単一トピック

【🚫 投稿済みリスト(絶対除外)】
{posted_block}

【🚫 ユーザー手動ブロックリスト】
{excluded_block}

【🚫 絶対避けるトピック(規約・収益化リスク)】
- 戦争被害者の死亡映像/グロ
- 個人(非公人)の犯罪被害
- 性的・暴力的・自傷
- 国内政治の党派色強い話題

【出力JSON(コードフェンス禁止)】
{{
  "selected": [
    {{
      "rank": 1,
      "score": 88,
      "title": "クリップタイトル(原文)",
      "source": "ソース名",
      "video_id": "YouTube ID",
      "url": "https://...",
      "buzz_reason": "なぜバズるか1行",
      "topic_jp": "日本語30字以内のトピック要約(投稿用)",
      "key_points_jp": ["重要ポイント日本語1", "ポイント2", "ポイント3"]
    }}
  ]
}}

【候補リスト】
{clips}
"""


def _load_posted() -> list[dict]:
    p = config.ROOT / "posted_history.json"
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("posted", [])
    except Exception:
        return []


def _load_excluded() -> list[list[str]]:
    p = config.ROOT / "excluded_topics.txt"
    if not p.exists():
        return []
    rules = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        toks = line.split()
        if toks:
            rules.append(toks)
    return rules


def _matches_excluded(text: str, rules: list[list[str]]) -> bool:
    lower = text.lower()
    return any(all(t.lower() in lower for t in r) for r in rules)


def select_top(items: list[dict], top_n: int = 1) -> dict:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set")
    client = anthropic.Anthropic(api_key=api_key)
    if not items:
        raise RuntimeError("候補クリップ0件")

    posted = _load_posted()
    posted_block = "\n".join(
        f"- [{p.get('posted_at','')[:10]}] {p.get('title','')}\n    src: {p.get('source','')}"
        for p in posted[-30:]
    ) or "（まだ投稿実績なし）"

    excluded_rules = _load_excluded()
    excluded_block = "\n".join(f"- {' + '.join(r)}" for r in excluded_rules) \
        or "（手動ブロックなし）"

    # ローカル除外フィルタ
    filtered = []
    for it in items:
        hay = f"{it['title']} {it.get('source','')}"
        if excluded_rules and _matches_excluded(hay, excluded_rules):
            print(f"  [excluded] {it['title'][:50]}", file=sys.stderr)
            continue
        filtered.append(it)

    clips_text = "\n".join(
        f"- [{i['source']}] {i['title']} (id={i['id']}, {i['duration_sec']}s, "
        f"views={i['view_count']}, {i['published_iso']}) {i['url']}"
        for i in filtered[:80]
    )

    prompt = SCORE_PROMPT.format(
        clips=clips_text,
        posted_block=posted_block,
        excluded_block=excluded_block,
    )
    msg = client.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = msg.content[0].text.strip()
    import re as _re
    if raw.startswith("```"):
        raw = _re.sub(r"^```(?:json)?\s*", "", raw)
        raw = _re.sub(r"\s*```$", "", raw)
    s = raw.find("{"); e = raw.rfind("}")
    return json.loads(raw[s:e + 1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=int, default=config.SOURCE_LOOKBACK_HOURS)
    ap.add_argument("--top", type=int, default=1)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    print(f"📡 海外ニュースYTチャンネル {len(config.SOURCE_CHANNELS)} 個から取得中...", file=sys.stderr)
    items = fetch_recent_clips(hours=args.hours)
    print(f"   → {len(items)} 件候補（{args.hours}h以内）", file=sys.stderr)
    print(f"🤖 Claudeで TOP{args.top} 選定中...", file=sys.stderr)
    result = select_top(items, top_n=args.top)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for s in result["selected"]:
            print(f"\n=== Rank {s['rank']} ({s['score']}点) ===")
            print(f"📌 {s['title']}")
            print(f"   {s['source']} / {s['url']}")
            print(f"💥 {s['buzz_reason']}")
            print(f"🇯🇵 {s['topic_jp']}")


if __name__ == "__main__":
    main()
