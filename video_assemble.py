"""元クリップを縦9:16に変換 + 日本語字幕オーバーレイ + 日本語ナレ + 出典クレジット"""
import math
import sys
from pathlib import Path

import numpy as np
from moviepy import (
    VideoFileClip, AudioFileClip, ImageClip, CompositeVideoClip,
    CompositeAudioClip, ColorClip, concatenate_videoclips, afx,
)
from PIL import Image, ImageDraw, ImageFont

import config
from subtitle_render import render_subtitle_image


# ============================================================
# 1. 元クリップを縦9:16にコンバート（背景blur + 中央元映像）
# ============================================================

def _portrait_clip(source_video: Path, start: float, end: float) -> VideoFileClip:
    """16:9 等の元クリップを 9:16 縦動画に変換。
    上下に元映像をぼかして引き伸ばし、中央に等倍で重ねる(YouTube Shorts定番レイアウト)。"""
    src = VideoFileClip(str(source_video)).subclipped(start, end)
    sw, sh = src.size

    target_w = config.VIDEO_WIDTH
    target_h = config.VIDEO_HEIGHT

    # 中央レイヤー(等倍)
    main_h = int(sh * (target_w / sw))   # 横を1080に揃えた時の高さ
    main = src.resized(width=target_w)

    # 背景レイヤー(ぼかし、縦いっぱい)
    if config.CLIP_LETTERBOX_FILL == "blur":
        # MoviePy 2.x: gaussian_blur は filter 経由
        try:
            from moviepy.video.fx import GaussianBlur
            bg = src.resized(height=target_h).with_effects([GaussianBlur(sigma=20)])
        except Exception:
            # フォールバック: 単に拡大コピー
            bg = src.resized(height=target_h)
        # bg を中央クロップ
        bg_w = bg.size[0]
        if bg_w > target_w:
            x_center = bg_w // 2
            x_offset = x_center - target_w // 2
            bg = bg.cropped(x1=x_offset, x2=x_offset + target_w)
    else:
        bg = ColorClip(size=(target_w, target_h), color=(0, 0, 0)).with_duration(src.duration)

    # 中央メイン位置(縦中央寄せ)
    main = main.with_position(("center", "center"))

    out = CompositeVideoClip(
        [bg, main],
        size=(target_w, target_h),
    ).with_duration(src.duration)
    return out


# ============================================================
# 2. 速報バナー
# ============================================================

def _hook_banner_clip(duration: float):
    if not getattr(config, "HOOK_BANNER_ENABLED", False):
        return None
    h = int(config.VIDEO_HEIGHT * config.HOOK_BANNER_HEIGHT_RATIO)
    w = config.VIDEO_WIDTH
    img = Image.new("RGBA", (w, h), config.HOOK_BANNER_COLOR + (235,))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(config.SUBTITLE_FONT_HOOK, config.HOOK_BANNER_FONT_SIZE)
    except Exception:
        font = ImageFont.load_default()
    text = config.HOOK_BANNER_TEXT
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(
        ((w - tw) // 2 - bbox[0], (h - th) // 2 - bbox[1]),
        text, fill=config.HOOK_BANNER_TEXT_COLOR, font=font,
        stroke_width=3, stroke_fill="black",
    )
    arr = np.array(img)
    clip = ImageClip(arr).with_duration(duration)
    y = int(config.VIDEO_HEIGHT * config.HOOK_BANNER_Y_RATIO)

    def pos_fn(t):
        if t < 0.4:
            offset = int((1 - t / 0.4) * h)
            return (0, y - offset)
        return (0, y)
    return clip.with_position(pos_fn)


# ============================================================
# 3. 出典クレジット
# ============================================================

def _credit_clip(source_name: str, duration: float):
    text = config.CREDIT_TEXT_PREFIX + source_name
    img = Image.new("RGBA", (config.VIDEO_WIDTH, config.CREDIT_FONT_SIZE * 2 + 20), (0, 0, 0, 180))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(config.SUBTITLE_FONT, config.CREDIT_FONT_SIZE)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(
        ((config.VIDEO_WIDTH - tw) // 2 - bbox[0], 10),
        text, fill=config.CREDIT_COLOR, font=font,
        stroke_width=2, stroke_fill="black",
    )
    arr = np.array(img)
    clip = ImageClip(arr).with_duration(duration)
    y = int(config.VIDEO_HEIGHT * config.CREDIT_Y_RATIO)
    return clip.with_position(("center", y))


# ============================================================
# 4. 字幕クリップ
# ============================================================

def _subtitle_clip(text: str, duration: float, emotion: str = "normal"):
    if not text.strip():
        return None
    is_hook = emotion == "hook"
    font_path = config.SUBTITLE_FONT_HOOK if is_hook else config.SUBTITLE_FONT
    font_size = config.SUBTITLE_FONT_SIZE_HOOK if is_hook else config.SUBTITLE_FONT_SIZE
    stroke_w = config.SUBTITLE_STROKE_WIDTH_HOOK if is_hook else config.SUBTITLE_STROKE_WIDTH

    img = render_subtitle_image(
        text=text,
        font_path=font_path,
        font_size=font_size,
        max_width=config.VIDEO_WIDTH - 80,
        normal_color="#FFE633" if is_hook else config.SUBTITLE_COLOR,
        emphasis_color="white" if is_hook else config.SUBTITLE_EMPHASIS_COLOR,
        stroke_color="#B30000" if is_hook else config.SUBTITLE_STROKE_COLOR,
        stroke_width=stroke_w,
        font_weight=None if is_hook else getattr(config, "SUBTITLE_FONT_WEIGHT", None),
    )
    arr = np.array(img)
    clip = ImageClip(arr).with_duration(duration)
    y_base = int(config.VIDEO_HEIGHT * config.SUBTITLE_Y_RATIO) - arr.shape[0] // 2
    return clip.with_position(("center", y_base))


# ============================================================
# 5. シーン構築 + 全体組立
# ============================================================

def _build_scene_segment(
    base_video: VideoFileClip, scene: dict,
    seg_start: float, seg_end: float, source_name: str,
):
    duration = float(scene.get("actual_audio_sec") or scene.get("duration_sec", 3.0))
    emotion = scene.get("emotion", "normal")

    # base からシーン分の長さを切り出し（全シーン分の base 全長を分割するイメージ）
    # ※ ここでは「base動画は字幕の総尺と同じ長さに事前ループ済み」を前提に、シーンごとに base_video.subclipped を返す
    seg = base_video.subclipped(seg_start, min(seg_end, base_video.duration))
    layers = [seg]

    sub = _subtitle_clip(scene.get("narration", ""), duration, emotion)
    if sub is not None:
        layers.append(sub)

    if emotion == "hook":
        banner = _hook_banner_clip(duration)
        if banner is not None:
            layers.append(banner)

    # 出典クレジットは全シーンに常時表示
    cred = _credit_clip(source_name, duration)
    layers.append(cred)

    composite = CompositeVideoClip(
        layers, size=(config.VIDEO_WIDTH, config.VIDEO_HEIGHT)
    ).with_duration(duration)
    return composite


def assemble(
    script: dict, audio_map: dict, source_video: Path,
    out_path: Path, source_name: str,
) -> Path:
    """元クリップを縦9:16に変換 → ナレ尺で再生速度合わせ → 字幕オーバーレイ → 出力"""
    clip_start = float(script.get("clip_start_sec", 0))
    clip_end = float(script.get("clip_end_sec", clip_start + 30))

    # 元素材を縦9:16ベースに
    base = _portrait_clip(source_video, clip_start, clip_end)

    # 全ナレ尺合計
    total_naration = sum(
        float(s.get("actual_audio_sec") or s.get("duration_sec", 3))
        for s in script["scenes"]
    )
    # base動画をナレ尺に合わせて速度調整（伸縮）
    if base.duration > 0:
        speed = base.duration / total_naration
        if speed != 1.0:
            try:
                from moviepy.video.fx import MultiplySpeed
                base = base.with_effects([MultiplySpeed(speed)])
            except Exception:
                pass

    # シーン分割
    scene_clips = []
    cursor = 0.0
    for sc in script["scenes"]:
        d = float(sc.get("actual_audio_sec") or sc.get("duration_sec", 3))
        seg = _build_scene_segment(base, sc, cursor, cursor + d, source_name)

        # 音声: 元音声(背景) + 日本語ナレ(主役)
        narr_path = audio_map[sc["scene_id"]]["audio_path"]
        narr = AudioFileClip(str(narr_path)).with_duration(max(0.1, d - 0.02))
        narr = narr.with_effects([afx.MultiplyVolume(config.NARRATION_VOLUME)])

        # 元音声をシーン分切り出し
        try:
            orig_audio = base.audio.subclipped(cursor, cursor + d).with_effects([
                afx.MultiplyVolume(config.ORIGINAL_AUDIO_VOLUME)
            ])
            seg = seg.with_audio(CompositeAudioClip([orig_audio, narr]))
        except Exception:
            seg = seg.with_audio(narr)

        scene_clips.append(seg)
        cursor += d

    final = concatenate_videoclips(scene_clips, method="compose")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.write_videofile(
        str(out_path),
        fps=config.VIDEO_FPS,
        codec="libx264",
        audio_codec="aac",
        threads=4,
    )
    return out_path
