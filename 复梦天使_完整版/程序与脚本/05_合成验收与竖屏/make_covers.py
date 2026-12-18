from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont


ROOT = Path("服务器渲染/angel_cuff_final_1217_1607/封面_截图版")
FONT = Path("C:/Windows/Fonts/msyhbd.ttc")
SMALL = Path("C:/Windows/Fonts/msyh.ttc")


def fit_crop(image, size):
    source_ratio = image.width / image.height
    target_ratio = size[0] / size[1]
    if source_ratio > target_ratio:
        width = int(image.height * target_ratio)
        left = (image.width - width) // 2
        image = image.crop((left, 0, left + width, image.height))
    else:
        height = int(image.width / target_ratio)
        top = (image.height - height) // 2
        image = image.crop((0, top, image.width, top + height))
    return image.resize(size, Image.Resampling.LANCZOS)


def cover_base(source, size, vertical=False):
    if not vertical:
        return fit_crop(source, size)
    background = fit_crop(source, size).filter(ImageFilter.GaussianBlur(18))
    foreground = source.copy()
    foreground.thumbnail((size[0], int(size[1] * .52)), Image.Resampling.LANCZOS)
    left = (size[0] - foreground.width) // 2
    top = int(size[1] * .24)
    background.paste(foreground, (left, top))
    return background


def draw_text(image, title, subtitle, vertical=False):
    draw = ImageDraw.Draw(image)
    scale = image.width / 1920
    title_size = int((86 if vertical else 76) * scale)
    subtitle_size = int(34 * scale)
    title_font = ImageFont.truetype(FONT, title_size)
    subtitle_font = ImageFont.truetype(SMALL, subtitle_size)
    if vertical:
        title_y = int(image.height * .055)
        box = (int(image.width * .06), title_y - 18, int(image.width * .94),
               title_y + title_size + subtitle_size + 34)
    else:
        title_y = int(image.height * .055)
        box = (int(image.width * .045), title_y - 14, int(image.width * .955),
               title_y + title_size + subtitle_size + 30)
    draw.rounded_rectangle(box, radius=int(20 * scale), fill=(20, 10, 42, 205),
                           outline=(255, 181, 235, 235), width=max(2, int(4 * scale)))
    draw.text((box[0] + int(22 * scale), title_y), title, font=title_font,
              fill=(255, 250, 255), stroke_width=max(2, int(4 * scale)),
              stroke_fill=(126, 32, 160))
    title_box = draw.textbbox((0, 0), title, font=title_font, stroke_width=2)
    subtitle_y = title_y + title_box[3] + int(8 * scale)
    draw.text((box[0] + int(24 * scale), subtitle_y), subtitle, font=subtitle_font,
              fill=(255, 220, 247), stroke_width=max(1, int(2 * scale)),
              stroke_fill=(54, 22, 83))
    return image


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    sources = {
        "站位版": Image.open(ROOT / "f1801.png").convert("RGB"),
        "动作版": Image.open(ROOT / "f9781.png").convert("RGB"),
    }
    titles = {
        "标题A": ("花了7天重做《复梦天使》", "Astra硬K动作｜三人MMD成片｜全曲60FPS"),
        "标题B": ("这次终于不僵了", "《复梦天使》三人MMD｜布料物理重做"),
    }
    ratios = {
        "16比9": ((1920, 1080), False),
        "4比3": ((1600, 1200), False),
        "9比16": ((1080, 1920), True),
    }
    for source_name, source in sources.items():
        for title_name, (title, subtitle) in titles.items():
            for ratio_name, (size, vertical) in ratios.items():
                output = ROOT / f"{source_name}_{title_name}_{ratio_name}.jpg"
                image = cover_base(source, size, vertical)
                draw_text(image, title, subtitle, vertical)
                image.save(output, quality=95, subsampling=0)


if __name__ == "__main__":
    main()
