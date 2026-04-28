"""world-news-shorts オーケストレーター

使い方:
  python main.py                       # news_fetcher で TOP1 自動選定 → 生成
  python main.py --video-id VIDEOID    # 特定YouTube動画を翻訳ショート化
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import config
import source_fetcher
import clip_pipeline
import tts
import video_assemble


def run(video_id: str | None = None, source_name: str | None = None,
        meta: dict | None = None) -> Path:
    config.ensure_dirs()

    if not tts.voicevox_alive():
        print(f"❌ VOICEVOX 未起動 ({config.VOICEVOX_HOST})")
        sys.exit(1)

    # === 1. ソース選定 ===
    if not video_id:
        print("📡 海外ニュース候補を取得中...")
        items = source_fetcher.fetch_recent_clips()
        result = source_fetcher.select_top(items, top_n=1)
        sel = result["selected"][0]
        video_id = sel["video_id"]
        source_name = sel["source"]
        meta = sel
        print(f"📌 [{source_name}] {sel['title']}")
        print(f"   {sel['url']}")
        print(f"💥 {sel['buzz_reason']}")
    else:
        meta = meta or {"title": video_id, "source": source_name or "?", "duration_sec": 0}

    # === 2. クリップ + 字幕DL ===
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = config.OUT_VIDEOS / ts
    run_dir.mkdir(parents=True, exist_ok=True)

    print(f"📥 元クリップDL中...")
    dl = clip_pipeline.download_clip(video_id, run_dir)
    if not dl["subtitle"]:
        print(f"⚠️ 字幕DL失敗。whisper transcribeに切替...")
        # TODO: whisper による文字起こしフォールバック（未実装）
        sys.exit(2)

    subs = clip_pipeline.parse_subtitle(dl["subtitle"])
    print(f"   字幕 {len(subs)} ブロック取得")

    # === 3. Claudeで翻訳台本生成 ===
    print(f"📜 Claudeで日本語Shorts台本生成中...")
    script = clip_pipeline.translate_to_jp_script(meta, subs)
    script.setdefault("_meta", {})
    script["_meta"]["timestamp"] = ts
    script["_meta"]["video_id"] = video_id
    script["_meta"]["source_name"] = source_name
    script["_meta"]["source_url"] = f"https://www.youtube.com/watch?v={video_id}"
    script["_meta"]["theme"] = meta.get("title", "")
    print(f"   タイトル候補: {script.get('title_candidates', [])}")
    print(f"   シーン数: {len(script['scenes'])}")
    print(f"   切出し区間: {script.get('clip_start_sec'):.1f}s - {script.get('clip_end_sec'):.1f}s")

    # === 履歴即時記録（重複防止） ===
    history_path = config.ROOT / "posted_history.json"
    try:
        history = json.loads(history_path.read_text(encoding="utf-8"))
    except Exception:
        history = {"posted": []}
    history["posted"].append({
        "posted_at": datetime.now().isoformat(),
        "timestamp": ts,
        "title": (script.get("title_candidates") or [meta.get("title", "")])[0],
        "video_id": video_id,
        "source": source_name,
        "topic_jp": meta.get("topic_jp", ""),
    })
    history["posted"] = history["posted"][-100:]
    history_path.write_text(
        json.dumps(history, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # === 4. 日本語ナレ生成 ===
    print(f"🔊 VOICEVOX 日本語ナレ生成中...")
    audio_map = tts.synthesize_all(script, run_dir)

    # === 5. 動画組立 ===
    print(f"🎬 動画組立中（元クリップ + JP字幕 + JPナレ + 出典）...")
    out_video = run_dir / f"{ts}_shorts.mp4"
    video_assemble.assemble(
        script=script,
        audio_map=audio_map,
        source_video=dl["video"],
        out_path=out_video,
        source_name=source_name,
    )

    # script.json と概要欄
    (run_dir / "script.json").write_text(
        json.dumps(script, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    title = (script.get("title_candidates") or [meta.get("title", "")])[0]
    src_url = script["_meta"]["source_url"]
    desc = (
        f"{title}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"  世界60秒ニュース / World Flash News\n"
        f"  海外ニュースを30秒で日本語要約\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"▼ 元動画 / Source\n"
        f"  {source_name}\n"
        f"  {src_url}\n\n"
        f"▼ 注意\n"
        f"  本動画は報道目的の引用・要約・翻訳を行っています。\n"
        f"  All rights of original footage belong to {source_name}.\n\n"
        f"#Shorts #海外ニュース #速報 #WorldNews"
    )
    (run_dir / "youtube_description.txt").write_text(desc, encoding="utf-8")

    print(f"\n✅ 完成: {out_video}")
    return out_video


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video-id", help="特定YouTube動画を翻訳ショート化")
    ap.add_argument("--source-name", help="ソース名(--video-id使用時)")
    a = ap.parse_args()
    run(video_id=a.video_id, source_name=a.source_name)


if __name__ == "__main__":
    main()
