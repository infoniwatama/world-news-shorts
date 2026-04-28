"""字幕画像レンダリング (PIL) - **強調** マークアップ対応"""
import re
from PIL import Image, ImageDraw, ImageFont

EMPH_RE = re.compile(r"\*\*([^*]+?)\*\*")


def _load_font(font_path: str, size: int, weight: int | None = None):
    f = ImageFont.truetype(font_path, size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def _split_emphasis(text: str) -> list[tuple[str, bool]]:
    """text → [(chunk, is_emph), ...]"""
    parts = []
    last = 0
    for m in EMPH_RE.finditer(text):
        if m.start() > last:
            parts.append((text[last:m.start()], False))
        parts.append((m.group(1), True))
        last = m.end()
    if last < len(text):
        parts.append((text[last:], False))
    return parts


def _bunsetsu_split(text: str) -> list[str]:
    """janomeで文節分割（簡易、辞書未インストール時はpunctuationで切る）"""
    try:
        from janome.tokenizer import Tokenizer
        t = Tokenizer()
        tokens = list(t.tokenize(text))
        chunks = []
        cur = ""
        for tok in tokens:
            pos = tok.part_of_speech.split(",")
            top = pos[0]
            sub = pos[1] if len(pos) > 1 else ""
            if cur and top in ("助詞", "助動詞", "記号") or sub in ("接尾", "非自立", "数"):
                cur += tok.surface
            else:
                if cur:
                    chunks.append(cur)
                cur = tok.surface
        if cur:
            chunks.append(cur)
        return chunks
    except Exception:
        return re.split(r"(?<=[。、！？])", text)


def _wrap_lines(parts: list[tuple[str, bool]], font, max_w: int, draw: ImageDraw.Draw):
    """文節ベースで行折返し。各行は [(chunk, emph), ...] の連続"""
    # まず全文を文節分割
    flat = []
    for chunk, emph in parts:
        for c in _bunsetsu_split(chunk):
            if c:
                flat.append((c, emph))
    lines: list[list[tuple[str, bool]]] = []
    cur: list[tuple[str, bool]] = []
    cur_w = 0
    space = 0
    for chunk, emph in flat:
        bbox = draw.textbbox((0, 0), chunk, font=font)
        w = bbox[2] - bbox[0]
        if cur_w + w + space > max_w and cur:
            lines.append(cur)
            cur = [(chunk, emph)]
            cur_w = w
        else:
            cur.append((chunk, emph))
            cur_w += w + space
    if cur:
        lines.append(cur)
    return lines


def render_subtitle_image(
    text: str,
    font_path: str,
    font_size: int,
    max_width: int,
    normal_color: str = "white",
    emphasis_color: str = "yellow",
    stroke_color: str = "black",
    stroke_width: int = 4,
    font_weight: int | None = None,
    line_gap: int = 10,
) -> Image.Image:
    if not text.strip():
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))

    font = _load_font(font_path, font_size, font_weight)
    parts = _split_emphasis(text)

    # 高さ計算用ダミー
    dummy = Image.new("RGBA", (max_width, 100))
    draw_dummy = ImageDraw.Draw(dummy)
    lines = _wrap_lines(parts, font, max_width, draw_dummy)

    # 高さ計算
    line_h = font_size + line_gap
    total_h = line_h * len(lines) + stroke_width * 2 + 20
    img = Image.new("RGBA", (max_width, total_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    y = stroke_width + 10
    for line in lines:
        # 行幅計算 → センタリング
        widths = []
        for chunk, _ in line:
            bbox = draw.textbbox((0, 0), chunk, font=font)
            widths.append(bbox[2] - bbox[0])
        total_w = sum(widths)
        x = (max_width - total_w) // 2

        for (chunk, emph), w in zip(line, widths):
            color = emphasis_color if emph else normal_color
            draw.text(
                (x, y), chunk, font=font, fill=color,
                stroke_width=stroke_width, stroke_fill=stroke_color,
            )
            x += w
        y += line_h
    return img
