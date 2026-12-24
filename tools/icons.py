"""icons.py — X-T2 4.41 icon table access + GVFF inspection/preview.

Icon id 0xFF00xxxx: xxxx 0..0xB20 -> main table 0x337A90 (12 B: u32 h<<16|w, u32 flags, u32 GVFF va);
xxxx == 0xB21 -> ICO_EXT 0x541A2C[0]; above -> no icon (limit movw #0xB21 at 4+14 sites).
GVFF parsing reuses xt3-cfw/tools/gvff.py (background rect + one path object).

    python icons.py info 0x2cb 0x612 ...        sizes, va, subpath bboxes
    python icons.py preview out.png 0x2cb ...    render previews (x8, subpath index labels)
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parent / "third_party" / "xt3_cfw" / "tools"))
import gvff  # noqa: E402

from fwimage import STOCK_BOOT  # noqa: E402

ICO_MAIN = 0x00337A90
ICO_EXT = 0x00541A2C
ICO_LIMIT = 0xB21


def entry(img: bytes, iid: int) -> tuple[int, int, int, int]:
    x = iid & 0xFFFF
    if x > ICO_LIMIT:
        raise KeyError(hex(iid))
    a = ICO_MAIN + 12 * x if x < ICO_LIMIT else ICO_EXT + 12 * (x - ICO_LIMIT)
    wh, fl, va = struct.unpack_from("<3I", img, a)
    return wh & 0xFFFF, wh >> 16, fl, va


def gvff_blob(img: bytes, va: int) -> bytes:
    assert img[va:va + 4] == b"GVFF", hex(va)
    nxt = img.find(b"GVFF", va + 4)
    return bytes(img[va:nxt])


def subpaths(blob: bytes):
    at, segs, pts = gvff.path_object(blob)
    return gvff.split(segs, pts)


def info(img: bytes, iid: int):
    w, h, fl, va = entry(img, iid)
    blob = gvff_blob(img, va)
    print(f"icon {iid:#x}: {w}x{h} flags={fl:#x} va={va:#x} gvff={len(blob)} B")
    try:
        for i, (s, p) in enumerate(subpaths(blob)):
            x0, y0, x1, y1 = gvff.bbox(p)
            print(f"   sub {i:2d}: {len(s):3d} segs  bbox x {x0:6.1f}..{x1:6.1f}  y {y0:6.1f}..{y1:6.1f}")
    except AssertionError as e:
        print("   (not a single-path icon:", e, ")")


def _poly(segs, pts, n=8):
    """flatten one subpath to a point list"""
    out, k, cur = [], 0, None
    for s in segs:
        t = s & ~1
        if t == 2:
            cur = pts[k]; out.append(cur)
        elif t == 4:
            cur = pts[k]; out.append(cur)
        elif t == 12:
            p1, p2, p3 = pts[k:k + 3]
            for j in range(1, n + 1):
                u = j / n; v = 1 - u
                out.append(tuple(v**3*a + 3*v*v*u*b + 3*v*u*u*c + u**3*d for a, b, c, d in zip(cur, p1, p2, p3)))
            cur = p3
        k += gvff.NPTS[t]
    return out


def render(blob: bytes, w: int, h: int, scale=8, label=True):
    from PIL import Image, ImageDraw
    im = Image.new("L", (w * scale, h * scale), 0)
    for i, (s, p) in enumerate(subpaths(blob)):
        poly = [(x * scale, -y * scale) for x, y in _poly(s, p)]
        if len(poly) >= 3:
            m = Image.new("L", im.size, 0)
            ImageDraw.Draw(m).polygon(poly, fill=255)
            im = Image.eval(Image.merge("L", [im]), lambda v: v)  # keep
            from PIL import ImageChops
            im = ImageChops.logical_xor(im.convert("1"), m.convert("1")).convert("L")  # even-odd
    rgb = Image.merge("RGB", [im, im, im])
    if label:
        d = ImageDraw.Draw(rgb)
        for i, (s, p) in enumerate(subpaths(blob)):
            x0, y0, x1, y1 = gvff.bbox(p)
            d.rectangle([x0 * scale, -y1 * scale, x1 * scale, -y0 * scale], outline=(255, 60, 60))
            d.text((x0 * scale + 2, -y1 * scale + 1), str(i), fill=(255, 200, 0))
    return rgb


def main():
    img = STOCK_BOOT.read_bytes()
    cmd = sys.argv[1]
    if cmd == "info":
        for a in sys.argv[2:]:
            info(img, int(a, 0))
    elif cmd == "preview":
        from PIL import Image
        out = Path(sys.argv[2]); ims = []
        for a in sys.argv[3:]:
            w, h, fl, va = entry(img, int(a, 0))
            ims.append(render(gvff_blob(img, va), w, h))
        W = sum(i.width for i in ims) + 10 * (len(ims) + 1); H = max(i.height for i in ims) + 20
        sheet = Image.new("RGB", (W, H), (40, 40, 90)); x = 10
        for i in ims:
            sheet.paste(i, (x, 10)); x += i.width + 10
        sheet.save(out); print("wrote", out)


if __name__ == "__main__":
    main()
