"""元クリップDL → 30秒切り出し → 字幕取得 → 翻訳 まで一連のパイプライン"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

import anthropic
from dotenv import load_dotenv

import config

load_dotenv(config.ROOT / ".env")


# ============================================================
# 1. yt-dlp で動画 + 自動字幕(英語) DL
# ============================================================

def download_clip(video_id: str, run_dir: Path) -> dict:
    """指定videoをmp4でDL + 英語自動字幕(srt)も取得"""
    run_dir.mkdir(parents=True, exist_ok=True)
    out_video = run_dir / "source.mp4"
    out_sub_base = run_dir / "source"  # 拡張子は yt-dlp が付ける

    if not out_video.exists():
        print(f"  📥 動画DL: {video_id}", flush=True)
        subprocess.check_call([
            "yt-dlp",
            f"https://www.youtube.com/watch?v={video_id}",
            "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
            "--merge-output-format", "mp4",
            "-o", str(out_video),
            "--no-warnings", "--quiet",
        ])

    # 自動字幕(英語) DL
    print(f"  📥 字幕DL(en): {video_id}", flush=True)
    subprocess.run([
        "yt-dlp",
        f"https://www.youtube.com/watch?v={video_id}",
        "--write-auto-sub", "--sub-lang", "en",
        "--sub-format", "srt", "--skip-download",
        "-o", str(out_sub_base),
        "--no-warnings", "--quiet",
    ], stderr=subprocess.DEVNULL)

    sub_path = None
    for c in run_dir.glob("source*.srt"):
        sub_path = c
        break
    for c in run_dir.glob("source*.vtt"):
        if not sub_path:
            sub_path = c
            break

    return {"video": out_video, "subtitle": sub_path}


# ============================================================
# 2. 字幕読み取り (SRT/VTT)
# ============================================================

def parse_subtitle(path: Path) -> list[dict]:
    """SRT or VTT を [{start, end, text}] のリストに"""
    if not path or not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    # SRTでもVTTでも同じパース戦略: 時間行 → テキスト行
    out = []
    blocks = re.split(r"\n\s*\n", text)
    for blk in blocks:
        lines = [ln.strip() for ln in blk.strip().splitlines() if ln.strip()]
        if not lines:
            continue
        # 時間行を探す
        time_re = re.compile(
            r"(\d+):(\d+):(\d+)[,\.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,\.](\d+)"
        )
        ti = next((i for i, ln in enumerate(lines) if time_re.search(ln)), None)
        if ti is None:
            continue
        m = time_re.search(lines[ti])
        s_h, s_m, s_s, s_ms, e_h, e_m, e_s, e_ms = m.groups()
        start = int(s_h) * 3600 + int(s_m) * 60 + int(s_s) + int(s_ms) / 1000
        end = int(e_h) * 3600 + int(e_m) * 60 + int(e_s) + int(e_ms) / 1000
        body = " ".join(lines[ti + 1:])
        # VTTのタグ除去
        body = re.sub(r"<[^>]+>", "", body)
        body = body.strip()
        if body:
            out.append({"start": start, "end": end, "text": body})
    return out


# ============================================================
# 3. Claudeで「30秒の見せ場」選定 + 日本語訳
# ============================================================

TRANSLATE_PROMPT = """あなたは海外ニュースを日本語Shorts化する編集者です。
以下の英語字幕(原文)から **「最もバズる30秒の見せ場」** を選び出し、日本語ナレーションに変換してください。

【元動画情報】
タイトル: {title}
ソース: {source}
動画長: {duration}秒

【タスク】
1. 動画の中から **30秒前後の見せ場** を選定（start_sec, end_sec）
2. その区間の英語をベースに、**日本語のニュースキャスター調ナレーション**を書く
3. 30秒で読める文字数(約150-200字)に圧縮
4. 重要キーワードは **二重アスタリスク** で強調

【ナレーション規則】
- 報道調(です・ます/体言止めミックス)、キャラ語尾NG
- 数字や固有名詞は原文を尊重(意訳しない)
- 視聴者を引き込む冒頭3秒(hook)を必ず作る
- 8-10シーン分割、1シーン15-25字

【出力JSON】
{{
  "clip_start_sec": 12.0,
  "clip_end_sec": 42.0,
  "title_candidates": ["案1【速報】〇〇", "案2 数字インパクト", "案3 引き伸ばし", "案4 疑問", "案5 損失回避"],
  "thumbnail_text": "サムネ煽り8字以内",
  "bgm_mood": "breaking | tech | investigation | scandal | lifestyle | general",
  "scenes": [
    {{
      "scene_id": 1,
      "narration": "日本語ナレーション本文",
      "duration_sec": 3.0,
      "emotion": "hook | normal | shock | climax | outro"
    }}
  ]
}}

【元字幕(英語、抜粋)】
{subtitles}
"""


def translate_to_jp_script(clip_meta: dict, subtitles: list[dict]) -> dict:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set")
    client = anthropic.Anthropic(api_key=api_key)

    sub_block = "\n".join(
        f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}"
        for s in subtitles[:200]
    )
    prompt = TRANSLATE_PROMPT.format(
        title=clip_meta.get("title", ""),
        source=clip_meta.get("source", ""),
        duration=clip_meta.get("duration_sec", "?"),
        subtitles=sub_block,
    )
    msg = client.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=4000,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = msg.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    s = raw.find("{"); e = raw.rfind("}")
    return json.loads(raw[s:e + 1])
