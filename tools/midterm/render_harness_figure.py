"""Render the SVG labels with the presentation's bundled fonts on any host."""
from io import BytesIO
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont


def render():
    root = Path(__file__).resolve().parents[2]
    source = root / "docs/figures/pv-agent-harness.svg"
    svg = ET.parse(source).getroot()
    labels = svg.findall("{http://www.w3.org/2000/svg}text")
    for label in labels:
        svg.remove(label)
    # Render shapes and arrows first. Relying on the host SVG text renderer
    # would silently substitute system fonts on machines without WenKai.
    width, height = 2560, 1440
    scale = width / int(svg.attrib["width"])
    raster = subprocess.run(
        ["rsvg-convert", "-w", str(width), "-h", str(height)],
        input=ET.tostring(svg), capture_output=True, check=True,
    )
    image = Image.open(BytesIO(raster.stdout)).convert("RGB")
    draw = ImageDraw.Draw(image)
    for label in labels:
        attrs = label.attrib
        filename = "LXGWWenKai-Regular.ttf"
        if attrs.get("font-style") == "oblique":
            filename = "SmileySans-Oblique.ttf"
        elif attrs.get("font-weight") == "500":
            filename = "LXGWWenKai-Medium.ttf"
        font = ImageFont.truetype(root / "assets/fonts" / filename,
                                  round(float(attrs["font-size"]) * scale))
        position = tuple(float(attrs[key]) * scale for key in ("x", "y"))
        anchor = "ms" if attrs["text-anchor"] == "middle" else "ls"
        draw.text(position, label.text, font=font, fill=attrs["fill"], anchor=anchor)
    image.save(source.with_suffix(".png"))


if __name__ == "__main__":
    render()
