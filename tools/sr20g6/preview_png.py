"""Turn raw offline renders into PNG files for review.

The Rust preview tests write one file per picture, named
`<name>-<width>x<height>.bgra`: top-down rows of blue, green, red, alpha
bytes. This writes `<name>.png` beside each one.

    python tools/sr20g6/preview_png.py <folder> [background as RRGGBB]

Pixels are composited over the background (black unless given), so a
transparent overlay page is still readable.
"""
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

NAME = re.compile(r"^(?P<name>.+)-(?P<w>\d+)x(?P<h>\d+)\.bgra$")


def convert(path: Path, background: tuple[int, int, int]) -> Path | None:
    match = NAME.match(path.name)
    if not match:
        return None
    width, height = int(match["w"]), int(match["h"])
    raw = np.frombuffer(path.read_bytes(), dtype=np.uint8)
    if raw.size != width * height * 4:
        raise SystemExit(f"{path.name}: {raw.size} bytes, expected {width * height * 4}")
    pixels = raw.reshape(height, width, 4).astype(np.float32)
    alpha = pixels[:, :, 3:4] / 255.0
    rgb = pixels[:, :, 2::-1] * alpha + np.array(background, dtype=np.float32) * (1.0 - alpha)
    out = path.with_name(match["name"] + ".png")
    Image.fromarray(rgb.round().astype(np.uint8), "RGB").save(out)
    return out


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    folder = Path(sys.argv[1])
    colour = sys.argv[2] if len(sys.argv) > 2 else "000000"
    background = tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))
    written = [out for path in sorted(folder.glob("*.bgra")) if (out := convert(path, background))]
    for out in written:
        print(out)
    if not written:
        raise SystemExit(f"no <name>-<width>x<height>.bgra files in {folder}")


if __name__ == "__main__":
    main()
