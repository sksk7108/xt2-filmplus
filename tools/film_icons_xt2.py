"""film_icons_xt2.py — new film icons for X-T2 4.41, from the stock CLASSIC CHROME icons.

Only the two letters are replaced (big + small); canister, perforations and background stay
byte for byte. Letter outlines/counter cuts/pad rule: xt3-cfw/tools/film_icons.py (camera-tested on X-T3).

  kind        template  size     big  small  used by
  menu_big    0x6E4     150x42   2    0      film menu row word[1]
  menu_small  0x5B5     36x36    4    0      film menu row word[4]
  pb36        0x2CB     36x36    4    0      film menu row word[6] + playback info element
  q           0x612     80x48    5    0      Q menu grid
  pb60        0x4F1     60x30    2    0      playback info element, big layouts (0x26FBBB0 / 0x2700ACC)

    python film_icons_xt2.py preview out.png NC NW     # letter pairs (big, small)
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import icons as ic

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "third_party" / "xt3_cfw" / "tools"))
import film_icons as xf  # noqa: E402
from gvff import area, bbox, glyph_paths, path_object, rebuild_inplace, split  # noqa: E402

KINDS = {
    "menu_big": (0x6E4, 2, 0),
    "menu_small": (0x5B5, 4, 0),
    "pb36": (0x2CB, 4, 0),
    "q": (0x612, 5, 0),
    "pb60": (0x4F1, 2, 0),
}


def templates(img: bytes) -> dict[str, bytes]:
    out = {}
    for kind, (iid, _, _) in KINDS.items():
        w, h, fl, va = ic.entry(img, iid)
        out[kind] = ic.gvff_blob(img, va)
    return out


def make_icons(img: bytes, big: str, small: str, font=None) -> dict[str, dict]:
    """-> {kind: {gvff, w, h, flags, template}}"""
    xf.require(big in xf.ALLOWED and small in xf.ALLOWED, "one capital letter or digit each")
    font = font or xf.TTF(xf.font_path())
    tpl = templates(img)
    out = {}
    for kind, (iid, big_at, small_at) in KINDS.items():
        t = tpl[kind]
        subs = split(*path_object(t)[1:])
        repl = {}
        for at, ch in ((big_at, big), (small_at, small)):
            sign = 1 if area(subs[at][1]) > 0 else -1
            repl[at] = xf.one_contour(xf.flatten(glyph_paths(font, ch, bbox(subs[at][1])), xf.CURVE_LINES), sign)
        g = rebuild_inplace(t, repl)
        xf.check_gvff(g)
        w, h, fl, _ = ic.entry(img, iid)
        out[kind] = {"gvff": g, "w": w, "h": h, "flags": fl, "template": iid}
    return out


# ---- ICO_EXT relocation (X-H1 Ultimate pattern, sites mapped to X-T2 4.41) -------------
# lookup: xxxx = id - 0xFF000000; xxxx <= 0xB20 -> main table, else ICO_EXT[xxxx - 0xB21],
# and every site rejects xxxx > limit (`cmp; bhi/movhi` = limit is the LAST valid id).
ICO_EXT_BASE_REFS = [0x02759238, 0x02759294, 0x027592F0, 0x0275934C]          # movw/movt 0x541A2C
ICO_EXT_MAX_REFS = [0x024B723C, 0x024B8E40, 0x024B9164, 0x024B9410, 0x024B9BE8,  # UI layer
                    0x02754340, 0x027543F8, 0x02758FC8, 0x0275921C, 0x02759278,  # resource lib
                    0x027592D4, 0x02759330, 0x02759484, 0x0275957C]
# NOT patched (same as X-H1): 0x24FA7E8 returns an icon id; 0xB9B630 0xBB1158 0xBB9884 0xBB98D0
# 0xDAD29C 0xDADF6C 0xDAEDBC 0xDAFA84.
ICO_EXT_STOCK_N = 7          # 0xB21..0xB27 ([1] empty, [2..6] = 240x160 bitmaps still in use)


def install(img, table_alloc, jobs: list[tuple[str, dict, object]]) -> dict:
    """jobs = [(name, icon dict from make_icons, allocator)] -> {name: icon id}.
    Relocates ICO_EXT (stock 7 entries + new + empty end entry) and raises the id limit."""
    import resources as rs
    blob = bytearray(img.bytes_at(ic.ICO_EXT, 12 * ICO_EXT_STOCK_N))
    ids, report = {}, []
    for name, g, alloc in jobs:
        va = alloc.alloc(g["gvff"], f"icon {name} (GVFF from {g['template']:#x})", align=16)
        iid = 0xFF000000 | (ic.ICO_LIMIT + len(blob) // 12)
        blob += struct.pack("<3I", (g["h"] << 16) | g["w"], g["flags"], va)
        ids[name] = iid
        report.append({"name": name, "id": f"{iid:#x}", "va": f"0x{va:X}", "len": len(g["gvff"]),
                       "cave": getattr(alloc, "name", "?")})
    blob += bytes(12)
    new = table_alloc.alloc(bytes(blob), f"ICO_EXT relocated: {ICO_EXT_STOCK_N} stock + {len(jobs)} + end", align=4)
    last = ic.ICO_LIMIT + ICO_EXT_STOCK_N + len(jobs) - 1
    for va in ICO_EXT_BASE_REFS:
        rs.patch_movw_movt(img, va, ic.ICO_EXT, new, "ICO_EXT base")
    for va in ICO_EXT_MAX_REFS:
        rs.patch_movw(img, va, ic.ICO_LIMIT, last, f"ICO id limit 0xB21 -> {last:#x}")
    return {"ids": ids, "table": f"0x{new:X}", "limit": f"{last:#x}", "icons": report}


def preview(img: bytes, pairs: list[str], path: Path):
    from PIL import Image, ImageDraw
    font = xf.TTF(xf.font_path())
    tpl = templates(img)
    rows = [("CC (stock)", [tpl[k] for k in KINDS])]
    for p in pairs:
        icons = make_icons(img, p[0], p[1], font)
        rows.append((p, [icons[k]["gvff"] for k in KINDS]))
    tiles = [[xf.render(g, 3) for g in r[1]] for r in rows]
    H = max(t.height for t in tiles[0]) + 10
    W = 120 + sum(t.width + 10 for t in tiles[0])
    s = Image.new("RGB", (W, H * len(rows) + 10), (30, 30, 30)); d = ImageDraw.Draw(s)
    for i, (r, ts) in enumerate(zip(rows, tiles)):
        d.text((8, 14 + i * H), str(r[0]), fill=(255, 255, 255)); x = 120
        for t in ts:
            s.paste(t, (x, 8 + i * H)); x += t.width + 10
    s.save(path)
    print("wrote", path, s.size, "| sizes:", {k: len(v) for k, v in zip(KINDS, rows[-1][1])})


if __name__ == "__main__":
    from fwimage import STOCK_BOOT
    if sys.argv[1] == "preview":
        preview(STOCK_BOOT.read_bytes(), sys.argv[3:], Path(sys.argv[2]))
