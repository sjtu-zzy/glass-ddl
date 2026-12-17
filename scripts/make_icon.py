"""Generate a multi-size Apple-style rounded-square Windows .ico file."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent


def render_icon(size: int = 256) -> Image.Image:
    """Render a crisp rounded-square Apple Blue icon with a white checkmark."""
    scale = 4
    hi = size * scale
    img = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    margin = int(hi * 0.06)
    radius = int(hi * 0.24)
    # Gradient fill
    grad = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    g_draw = ImageDraw.Draw(grad)
    for y in range(margin, hi - margin):
        t = (y - margin) / max(1, (hi - 2 * margin))
        r = int(56 + (0 - 56) * t)
        g = int(152 + (102 - 152) * t)
        b = int(255 + (230 - 255) * t)
        g_draw.line([(margin, y), (hi - margin, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (hi, hi), 0)
    m_draw = ImageDraw.Draw(mask)
    m_draw.rounded_rectangle(
        [margin, margin, hi - margin, hi - margin],
        radius=radius,
        fill=255,
    )
    img.paste(grad, (0, 0), mask)

    # White checkmark
    draw = ImageDraw.Draw(img)
    stroke = max(4, int(hi * 0.075))
    p1 = (int(hi * 0.28), int(hi * 0.52))
    p2 = (int(hi * 0.43), int(hi * 0.67))
    p3 = (int(hi * 0.72), int(hi * 0.34))
    draw.line([p1, p2, p3], fill=(255, 255, 255, 255), width=stroke, joint="curve")
    for pt in (p1, p2, p3):
        r = stroke // 2
        draw.ellipse([pt[0] - r, pt[1] - r, pt[0] + r, pt[1] + r], fill=(255, 255, 255, 255))

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    assets_dir = ROOT / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    out_ico = assets_dir / "glass_ddl.ico"
    base = render_icon(256)
    base.save(
        out_ico,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Saved icon to {out_ico}")


if __name__ == "__main__":
    main()
