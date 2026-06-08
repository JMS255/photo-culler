"""Generate Photo Culler app icon — icon.ico + icon_256.png"""

import io, os, struct
from PIL import Image, ImageDraw

BG      = (26, 23, 20)
COPPER  = (192, 127, 74)
COPPER2 = (220, 165, 110)
DARK    = (14, 12, 10)


def make_frame(s: int) -> Image.Image:
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d   = ImageDraw.Draw(img)

    rad = max(4, s // 5)
    d.rounded_rectangle([0, 0, s-1, s-1], radius=rad, fill=BG + (255,))

    pad = s * 0.10
    top = s * 0.32
    bot = s * 0.82
    d.rounded_rectangle([pad, top, s-pad, bot],
                         radius=max(2, s*0.07), fill=COPPER + (255,))

    vx1, vx2 = s*0.36, s*0.56
    vy1, vy2 = top - s*0.10, top + s*0.01
    d.rounded_rectangle([vx1, vy1, vx2, vy2],
                         radius=max(1, s*0.03), fill=COPPER + (255,))

    fx, fy, fr = s*0.72, top - s*0.07, s*0.045
    d.ellipse([fx-fr, fy-fr, fx+fr, fy+fr], fill=COPPER2 + (200,))

    cx  = s * 0.50
    cy  = (top + bot) / 2 + s * 0.02
    lw  = max(1, s // 40)
    for r, fill, outline in [
        (s*0.225, DARK+(255,),    COPPER2+(255,)),
        (s*0.145, (30,24,18,255), COPPER2+(180,)),
        (s*0.075, DARK+(255,),    None),
    ]:
        kw = dict(fill=fill)
        if outline:
            kw["outline"] = outline
            kw["width"]   = lw
        d.ellipse([cx-r, cy-r, cx+r, cy+r], **kw)

    if s >= 32:
        gx = cx - s*0.145*0.45
        gy = cy - s*0.145*0.45
        gr = max(1, s*0.03)
        d.ellipse([gx-gr, gy-gr, gx+gr, gy+gr], fill=(255, 245, 230, 160))

    return img


def save_ico(frames: dict, path: str):
    """Write a proper multi-size PNG-compressed ICO file."""
    sizes = sorted(frames.keys())
    n     = len(sizes)

    # Encode each frame as PNG bytes
    png_bufs = []
    for s in sizes:
        buf = io.BytesIO()
        frames[s].convert("RGBA").save(buf, format="PNG")
        png_bufs.append(buf.getvalue())

    header_size = 6 + n * 16
    offsets = []
    cur = header_size
    for data in png_bufs:
        offsets.append(cur)
        cur += len(data)

    out = io.BytesIO()
    out.write(struct.pack("<HHH", 0, 1, n))  # ICONDIR

    for i, s in enumerate(sizes):
        w = 0 if s == 256 else s   # 256 is stored as 0 in ICO spec
        out.write(struct.pack("<BBBBHHII",
            w, w,           # width, height
            0,              # color count (0 = true color)
            0,              # reserved
            1,              # color planes
            32,             # bpp
            len(png_bufs[i]),
            offsets[i],
        ))

    for data in png_bufs:
        out.write(data)

    with open(path, "wb") as f:
        f.write(out.getvalue())


def main():
    sizes  = [16, 32, 48, 64, 128, 256]
    frames = {s: make_frame(s) for s in sizes}

    here = os.path.dirname(os.path.abspath(__file__))

    ico = os.path.join(here, "icon.ico")
    save_ico(frames, ico)
    print(f"Saved {ico}  ({os.path.getsize(ico)//1024} KB)")

    png = os.path.join(here, "icon_256.png")
    frames[256].save(png, format="PNG")
    print(f"Saved {png}")


if __name__ == "__main__":
    main()
