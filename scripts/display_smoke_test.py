from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from inky_dashboard.display import WaveshareDisplay
from inky_dashboard.rendering import load_font, save_preview


def smoke_image(label: str) -> Image.Image:
    image = Image.new("1", (800, 480), 255)
    draw = ImageDraw.Draw(image)
    title = load_font(56, True)
    body = load_font(24)
    draw.rectangle((0, 0, 799, 479), outline=0, width=4)
    draw.text((44, 42), "Inky Dashboard", font=title, fill=0)
    draw.text((48, 126), f"Teste de atualização: {label}", font=body, fill=0)
    draw.rectangle((48, 190, 752, 364), outline=0, width=3)
    for index in range(0, 704, 32):
        if index % 64 == 0:
            draw.rectangle((48 + index, 190, 48 + index + 32, 364), fill=0)
    draw.text((48, 410), "Se esta imagem apareceu, o driver e o SPI estão respondendo.", font=body, fill=0)
    return image


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Waveshare 7.5 V2 display smoke tests.")
    parser.add_argument("--mode", choices=["full", "fast", "partial", "all"], default="all")
    args = parser.parse_args()

    display = WaveshareDisplay()
    modes = ["full", "fast", "partial"] if args.mode == "all" else [args.mode]
    for mode in modes:
        image = smoke_image(mode)
        save_preview(image)
        display.update(image, mode, (0, 0, 800, 480))
        print(f"ok: {mode}")


if __name__ == "__main__":
    main()
