"""Rasterize the project deck to a multi-page PDF using its PowerPoint layout."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

ROOT = Path(__file__).resolve().parents[1]
PPTX = ROOT / "LatentLap_Energy_Estimation_Visual.pptx"
PDF = ROOT / "LatentLap_Energy_Estimation_Visual.pdf"
WIDTH, HEIGHT = 1600, 900
FONT_REG = Path("C:/Windows/Fonts/arial.ttf")
FONT_BOLD = Path("C:/Windows/Fonts/arialbd.ttf")


def color_of(shape, default=(8, 11, 16)):
    try:
        value = shape.fill.fore_color.rgb
        if value:
            return tuple(bytes.fromhex(str(value)))
    except Exception:
        pass
    return default


def text_color(paragraph):
    try:
        value = paragraph.font.color.rgb
        if value:
            return tuple(bytes.fromhex(str(value)))
    except Exception:
        pass
    try:
        run = paragraph.runs[0]
        value = run.font.color.rgb
        if value:
            return tuple(bytes.fromhex(str(value)))
    except Exception:
        pass
    return (244, 247, 251)


def wrap_words(draw, text, font, max_width):
    lines = []
    for hard_line in text.splitlines() or [""]:
        words = hard_line.split()
        line = ""
        for word in words:
            candidate = word if not line else line + " " + word
            if line and draw.textbbox((0, 0), candidate, font=font)[2] > max_width:
                lines.append(line); line = word
            else:
                line = candidate
        lines.append(line)
    return lines


def render_slide(slide, scale_x, scale_y):
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (8, 11, 16))
    draw = ImageDraw.Draw(canvas)
    for shape in slide.shapes:
        x = round(shape.left * scale_x); y = round(shape.top * scale_y)
        w = max(1, round(shape.width * scale_x)); h = max(1, round(shape.height * scale_y))
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            picture = Image.open(shape.image.blob if False else __import__("io").BytesIO(shape.image.blob)).convert("RGB")
            picture = picture.resize((w, h), Image.Resampling.LANCZOS)
            canvas.paste(picture, (x, y))
            draw = ImageDraw.Draw(canvas)
            continue

        try:
            kind = str(shape.auto_shape_type).lower()
        except Exception:
            kind = ""
        fill = color_of(shape)
        if "rectangle" in kind or "round" in kind:
            radius = max(8, round(14 * scale_x)) if "round" in kind else 0
            draw.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=fill)

        if not getattr(shape, "has_text_frame", False) or not shape.text_frame.text:
            continue
        tf = shape.text_frame
        mx = round(tf.margin_left * scale_x) if tf.margin_left else 0
        my = round(tf.margin_top * scale_y) if tf.margin_top else 0
        left = x + mx; max_width = max(1, w - mx - (round(tf.margin_right * scale_x) if tf.margin_right else 0))
        blocks = []
        total_height = 0
        for paragraph in tf.paragraphs:
            raw_text = paragraph.text
            if not raw_text:
                continue
            points = paragraph.font.size.pt if paragraph.font.size else 16
            px = max(12, round(points * HEIGHT / 540))
            bold = bool(paragraph.font.bold)
            font_path = FONT_BOLD if bold else FONT_REG
            try: font = ImageFont.truetype(str(font_path), px)
            except OSError: font = ImageFont.load_default()
            lines = wrap_words(draw, raw_text, font, max_width)
            line_height = round(px * 1.22)
            gap = round(paragraph.space_after.pt * HEIGHT / 540) if paragraph.space_after else round(px * .45)
            blocks.append((lines, font, text_color(paragraph), line_height, paragraph.alignment))
            total_height += len(lines) * line_height + gap
        if not blocks:
            continue
        if str(tf.vertical_anchor).endswith("MIDDLE (3)") or "MIDDLE" in str(tf.vertical_anchor):
            top = y + max(my, (h - total_height) // 2)
        else:
            top = y + my
        cursor_y = top
        for lines, font, fill_text, line_height, alignment in blocks:
            for line in lines:
                line_width = draw.textbbox((0, 0), line, font=font)[2]
                if str(alignment).endswith("RIGHT (3)"):
                    tx = x + w - line_width - 4
                elif str(alignment).endswith("CENTER (2)"):
                    tx = x + (w - line_width) // 2
                else:
                    tx = left
                draw.text((tx, cursor_y), line, fill=fill_text, font=font)
                cursor_y += line_height
            cursor_y += round(line_height * .35)
    return canvas


def main():
    deck = Presentation(PPTX)
    scale_x = WIDTH / deck.slide_width
    scale_y = HEIGHT / deck.slide_height
    pages = [render_slide(slide, scale_x, scale_y) for slide in deck.slides]
    pages[0].save(PDF, "PDF", save_all=True, append_images=pages[1:], resolution=150.0)
    print(f"Saved {PDF} ({len(pages)} pages)")


if __name__ == "__main__":
    main()
