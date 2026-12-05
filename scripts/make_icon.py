"""Generates the app icons: .ico (Windows), .icns (macOS) and PNGs (Linux). Run: python scripts/make_icon.py"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "assets"
S = 1024  # draw large, downscale for crisp edges


def gradient(size, top, bottom):
    img = Image.new("RGBA", (size, size))
    d = ImageDraw.Draw(img)
    for y in range(size):
        t = y / (size - 1)
        d.line([(0, y), (size, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)) + (255,))
    return img


def draw() -> Image.Image:
    bg = gradient(S, (99, 102, 241), (139, 92, 246))  # indigo -> violet
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((40, 40, S - 40, S - 40), radius=230, fill=255)
    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icon.paste(bg, (0, 0), mask)

    d = ImageDraw.Draw(icon)
    white = (255, 255, 255, 255)
    w = 64
    # open box (tray)
    d.rounded_rectangle((250, 520, 774, 800), radius=60, outline=white, width=w)
    d.rectangle((250 + w, 500, 774 - w, 560), fill=(0, 0, 0, 0))
    d.line([(250, 560), (420, 560), (460, 630), (564, 630), (604, 560), (774, 560)], fill=white, width=w, joint="curve")
    # arrow dropping into the box
    d.line([(512, 210), (512, 470)], fill=white, width=w)
    d.polygon([(392, 380), (632, 380), (512, 510)], fill=white)
    return icon


def main():
    OUT.mkdir(exist_ok=True)
    big = draw()
    big.resize((256, 256), Image.LANCZOS).save(OUT / "rulebox.png")
    big.resize((256, 256), Image.LANCZOS).save(
        OUT / "rulebox.ico", sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)])
    big.resize((1024, 1024), Image.LANCZOS).save(OUT / "rulebox.icns")
    for size in (16, 32, 48, 64, 128, 256, 512):  # Linux hicolor theme sizes
        big.resize((size, size), Image.LANCZOS).save(OUT / f"rulebox-{size}.png")
    print("Icons written to", OUT)


if __name__ == "__main__":
    main()
