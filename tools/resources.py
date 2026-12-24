"""resources.py — X-T2 4.41 MSG_EXT (extension text) table relocation and growth.

Stock: main messages 1..0xC8D (per-language table *0x226A700, props at 0x1E0000+id*10);
extension messages 0xC8E..0xC93 in MSG_EXT 0x54163C, 66-byte entries
{u16 text[28] (ASCII +0xE100), u16 props[5]}. Valid id test everywhere: (id-1) <= 0xC92.
Sites were mapped one by one from X-H1 Ultimate (see notes/xt2_resource_sites.json).

Limit semantics (stock): real entries 0xC8E..0xC92, 0xC93 = empty end entry.
  * MSG_LIMIT sites    (movw #0xC92): accept id-1 <= 0xC92 -> real entries + end entry
  * MSG_LIMIT_M1 sites (movw #0xC91): accept id-1 <= 0xC91 -> real entries only
    (e.g. text renderer 0x2752708 returns 0 above it -> camera hangs on a menu row).
After growth we keep exactly that: new real entries, then a fresh empty end entry;
MSG_LIMIT = last_real, MSG_LIMIT_M1 = last_real - 1.
"""
from __future__ import annotations

import struct

from fwimage import Allocator, Image

MSG_EXT_OLD = 0x0054163C
MSG_EXT_FIRST = 0x0C8E
MSG_EXT_STOCK_N = 6          # 0xC8E..0xC93
MSG_PROPS = 0x001E0000
MSG_LIMIT = 0x0C92           # stock: last valid id - 1

MSG_EXT_BASE_REFS = [0x02758AEC, 0x02758B7C, 0x02758C58, 0x02758CE4, 0x02758D70, 0x027590CC]
MSG_LIMIT_REFS = [  # movw rX, #0xC92
    0x024B71D0, 0x024B7528, 0x024B7DE0, 0x024B8F30, 0x024B93A4, 0x024B9B7C, 0x024D8964, 0x024D8B8C,
    0x027535C0, 0x0275387C, 0x02754314, 0x02754398, 0x027549DC, 0x02755220,
    0x02758AD0, 0x02758B60, 0x02758C3C, 0x02758CC8, 0x02758D54, 0x02758DC0, 0x02758E6C, 0x02758F94,
    0x02759028, 0x027590A8, 0x02759190, 0x027593AC, 0x027594E0,
]
MSG_LIMIT_M1_REFS = [0x02752798, 0x02758BDC]  # movw rX, #0xC91
# 0x02759070 (movw #0xC92) intentionally kept: X-H1 Ultimate keeps its twin 0x029FFE70 stock
# (indexes the main language table directly).

PROPS_NAME = (380, 216, 30, 36, 48)    # = CLASSIC CHROME name 0x4F5
PROPS_DESC = (60, 312, 30, 36, 48)     # = CLASSIC CHROME description 0x58A


def movw_imm(w: int) -> int:
    return (((w >> 16) & 0xF) << 12) | (w & 0xFFF)


def set_movw_imm(w: int, imm: int) -> int:
    return (w & 0xFFF0F000) | ((imm >> 12) << 16) | (imm & 0xFFF)


def patch_movw(img: Image, va: int, old: int, new: int, why: str):
    w = img.u32(va)
    if (w & 0x0FF00000) != 0x03000000 or movw_imm(w) != old:
        raise SystemExit(f"0x{va:08X}: expected movw #{old:#x}, got {w:08x}")
    img.patch_u32(va, w, set_movw_imm(w, new), why)


def patch_movw_movt(img: Image, va: int, old: int, new: int, why: str):
    w = img.u32(va)
    rd = (w >> 12) & 0xF
    if (w & 0x0FF00000) != 0x03000000 or movw_imm(w) != (old & 0xFFFF):
        raise SystemExit(f"0x{va:08X}: expected movw lo {old & 0xFFFF:#x}, got {w:08x}")
    for k in range(1, 6):
        w2 = img.u32(va + 4 * k)
        if (w2 & 0x0FF00000) == 0x03400000 and ((w2 >> 12) & 0xF) == rd:
            if movw_imm(w2) != old >> 16:
                raise SystemExit(f"0x{va + 4 * k:08X}: movt hi mismatch")
            img.patch_u32(va, w, set_movw_imm(w, new & 0xFFFF), why + " (lo)")
            img.patch_u32(va + 4 * k, w2, set_movw_imm(w2, new >> 16), why + " (hi)")
            return
    raise SystemExit(f"0x{va:08X}: no movt for r{rd}")


def encode_text(text: str) -> bytes:
    codes = [((ord(ch) - 0x1F00) & 0xFFFF) if ord(ch) <= 0xFF else ord(ch) for ch in text] + [0]
    enc = struct.pack(f"<{len(codes)}H", *codes)
    if len(enc) > 56:
        raise SystemExit(f"MSG_EXT text too long ({len(text)} chars, max 27): {text!r}")
    return enc.ljust(56, b"\0")


def add_msg_ext(img: Image, alloc: Allocator, entries: list[tuple[str, tuple[int, ...]]]) -> list[int]:
    """Relocate MSG_EXT and append entries; returns their message ids."""
    old = img.bytes_at(MSG_EXT_OLD, MSG_EXT_STOCK_N * 66)
    blob = bytearray(old)
    ids = []
    for text, props in entries:
        ids.append(MSG_EXT_FIRST + len(blob) // 66)
        blob += encode_text(text) + struct.pack("<5H", *props)
    blob += bytes(66)                                    # fresh empty end entry
    new_va = alloc.alloc(bytes(blob), f"MSG_EXT relocated + {len(entries)} entries + end", align=4)
    last = ids[-1]
    for va in MSG_EXT_BASE_REFS:
        patch_movw_movt(img, va, MSG_EXT_OLD, new_va, "MSG_EXT base")
    for va in MSG_LIMIT_REFS:
        patch_movw(img, va, MSG_LIMIT, last, f"MSG limit 0xC92 -> {last:#x} (real+end)")
    for va in MSG_LIMIT_M1_REFS:
        patch_movw(img, va, MSG_LIMIT - 1, last - 1, f"MSG limit-1 0xC91 -> {last - 1:#x} (real only)")
    return ids
