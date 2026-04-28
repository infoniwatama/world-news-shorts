"""world-news-shorts のグローバル設定"""
from pathlib import Path

ROOT = Path(__file__).parent

# ===== 出力パス =====
OUT_CLIPS = ROOT / "output" / "clips"            # 元クリップDL先
OUT_VIDEOS = ROOT / "output" / "videos"          # 完成動画
OUT_SCRIPTS = ROOT / "output" / "scripts"        # 翻訳台本

# ===== アセット =====
ASSETS_FONTS = ROOT / "assets" / "fonts"

# ===== Claude API =====
CLAUDE_MODEL = "claude-opus-4-7"
CLAUDE_MAX_TOKENS = 4000

# ===== VOICEVOX (日本語ナレーション) =====
VOICEVOX_HOST = "http://localhost:50021"
VOICEVOX_SPEAKER_ID = 13     # 青山龍星(報道調)。低めで権威感欲しいなら 11 (玄野武宏)
VOICEVOX_SPEED = 1.05
VOICEVOX_PITCH = 0.0
VOICEVOX_INTONATION = 1.05

# ===== 海外ニュース YouTube公式チャンネル =====
# yt-dlp で channel URL から最新動画を取得
SOURCE_CHANNELS = {
    "BBC News":    "https://www.youtube.com/@BBCNews",
    "Reuters":     "https://www.youtube.com/@Reuters",
    "Associated Press": "https://www.youtube.com/@AP",
    "Al Jazeera English": "https://www.youtube.com/@aljazeeraenglish",
    "DW News":     "https://www.youtube.com/@dwnews",
    "France 24":   "https://www.youtube.com/@FRANCE24English",
    "Guardian News": "https://www.youtube.com/@guardiannews",
    "CNBC":        "https://www.youtube.com/@CNBC",
    "Bloomberg":   "https://www.youtube.com/@markets",
    "CNA":         "https://www.youtube.com/@channelnewsasia",
}

# 検索対象期間（時間）
SOURCE_LOOKBACK_HOURS = 24
# 各チャンネル最大何本ピックアップして候補に入れるか
MAX_PER_CHANNEL = 8

# ===== 動画 (Shorts縦9:16) =====
VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30
TARGET_DURATION_SEC = 30      # 完成動画の目標尺

# ===== 元クリップ加工 =====
CLIP_MAX_SOURCE_DURATION = 90  # この秒数を超える元動画は中央30秒を使う
CLIP_LETTERBOX_FILL = "blur"   # "blur" | "black"  -- 16:9素材を縦9:16に納める方法

# ===== 字幕 =====
SUBTITLE_FONT_HOOK = str(ROOT / "assets" / "fonts" / "851CHIKARA-DZUYOKU_kanaA.ttf")
SUBTITLE_FONT = str(ROOT / "assets" / "fonts" / "NotoSansJP-Variable.ttf")
SUBTITLE_FONT_WEIGHT = 900
SUBTITLE_FONT_SIZE = 64
SUBTITLE_FONT_SIZE_HOOK = 110
SUBTITLE_STROKE_WIDTH = 5
SUBTITLE_STROKE_WIDTH_HOOK = 9
SUBTITLE_Y_RATIO = 0.78        # 下寄せ（元映像の人物に被らない）
SUBTITLE_COLOR = "white"
SUBTITLE_STROKE_COLOR = "#0a1f3a"
SUBTITLE_EMPHASIS_COLOR = "#FFE633"

# 元音声と日本語ナレ どちらを主にするか
ORIGINAL_AUDIO_VOLUME = 0.20    # 原音は背景レベル
NARRATION_VOLUME = 1.20         # 日本語ナレ主役

# 速報バナー（hookシーン上部）
HOOK_BANNER_ENABLED = True
HOOK_BANNER_TEXT = "速報"
HOOK_BANNER_COLOR = (220, 30, 30)
HOOK_BANNER_TEXT_COLOR = "white"
HOOK_BANNER_HEIGHT_RATIO = 0.10
HOOK_BANNER_Y_RATIO = 0.06
HOOK_BANNER_FONT_SIZE = 88

# 出典クレジット（必須・著作権保護）
CREDIT_TEXT_PREFIX = "出典: "    # → "出典: BBC News"
CREDIT_FONT_SIZE = 36
CREDIT_Y_RATIO = 0.95
CREDIT_COLOR = "white"


def ensure_dirs():
    for p in (OUT_CLIPS, OUT_VIDEOS, OUT_SCRIPTS, ASSETS_FONTS):
        p.mkdir(parents=True, exist_ok=True)
