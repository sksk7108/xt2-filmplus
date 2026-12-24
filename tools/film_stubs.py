"""film_stubs.py — X-T2 4.41 port of the X-H1 Ultimate multi-film imaging stubs.

All addresses are X-T2 4.41; see notes/classic_neg_v2_map.md for the evidence
(every hook site was matched against X-H1 2.15 instruction-by-instruction).

New film modes are FIRST_MODE .. FIRST_MODE+N-1; custom slot = mode - (FIRST_MODE-1)
is written into ctx[+0x91] by the mode_jump trampoline and read by the imaging stubs.
"""
from __future__ import annotations

import struct

from fwimage import Allocator, Image, assemble, branch

# ---- imaging functions (X-T2) ---------------------------------------------
BUILD_CURVE_1CH = 0x015703F8
STILL_CURVE_COPY = 0x01570668      # stock first word 0xE92D4830 push {r4,r5,fp,lr}
LV_CURVE_ENTRY = 0x0156D348
LV_CURVE_PACK = 0x0156D00C
MATRIX_HOOK = 0x0156FCEC           # stock 0xE5D53046 ldrb r3,[r5,#0x46]

# ---- mode_jump ------------------------------------------------------------
MODE_JUMP = 0x0157A5D8             # r1 = mode, *r0 = preset (r0 = ctx+0x52)
MODE_JUMP_BODY = 0x0157A5E0        # sub r1, r1, #1
MODE_JUMP_DEFAULT_SITE = 0x0157A5EC
MODE_JUMP_DEFAULT = 0x0157A68C
MODE_JUMP_STORE = 0x0157A698       # strb r3, [r0]; epilogue

CTX_PRESET_OFF = 0x52
CTX_SLOT_OFF = 0x91
PRESET_SAFE = 1                    # only used by empty stock mode 6

FIRST_MODE = 19
DEV_OF_MODE = -3                   # X-T2 dev ids end at 15 (no ETERNA): mode 19 -> dev 16

# (site, stock default target, in-range target or None, index reg bias, description)
# bias: value subtracted from r3 at the site to get slot0 (r3 = mode or mode-1).


def _a(src: str, va: int) -> bytes:
    blob = assemble(src, va)
    if not blob:
        raise SystemExit(f"assembly failed @0x{va:08X}")
    return blob


def stub_curve_3ch(va: int, curves_va: int, n: int) -> bytes:
    return _a(f"""
        push {{r4, r5, r6, lr}}
        mov  r4, r0
        mov  r5, r1
        bl   {BUILD_CURVE_1CH:#x}
        ldrb r3, [r4, #0x51]
        cmp  r3, #0
        beq  dup
        ldrb r3, [r4, #0x144]
        cmp  r3, #1
        beq  dup
        ldrb r3, [r4, #{CTX_SLOT_OFF:#x}]
        sub  r3, r3, #1
        cmp  r3, #{n - 1}
        bhi  dup
        movw r0, #{curves_va & 0xFFFF:#x}
        movt r0, #{curves_va >> 16:#x}
        add  r6, r3, r3, lsl #2
        add  r6, r6, r3, lsl #4
        add  r0, r0, r6, lsl #3
        mov  r1, r5
        add  r2, r5, #0xa8
    copy:
        ldrh r3, [r0], #2
        strh r3, [r1], #2
        cmp  r1, r2
        bne  copy
        b    done
    dup:
        mov  r0, r5
        add  r2, r5, #0x38
    dloop:
        ldrh r3, [r0]
        strh r3, [r0, #0x38]
        strh r3, [r0, #0x70]
        add  r0, r0, #2
        cmp  r0, r2
        bne  dloop
    done:
        pop  {{r4, r5, r6, pc}}
    """, va)


def stub_still_copy_3ch(va: int, curve_stub_va: int) -> bytes:
    # 1:1 port of X-H1 build_still_copy_3ch_stub; X-T2 0x1570668 is 48/48 identical to X-H1.
    return _a(f"""
        push {{r4, fp, lr}}
        add  fp, sp, #8
        sub  sp, sp, #0xb4
        mov  r4, r1
        sub  r1, fp, #0xb4
        sub  r2, fp, #0xb6
        sub  r3, fp, #0xb8
        bl   {curve_stub_va:#x}
        sub  r3, fp, #0xb4
        mov  r2, r4
        sub  ip, fp, #0x7c
    loop:
        ldrh r1, [r3]
        strh r1, [r2, #0x4a]
        ldrh r1, [r3, #2]
        strh r1, [r2, #0x4c]
        ldrh r0, [r3, #0x38]
        strh r0, [r2, #0x86]
        ldrh r0, [r3, #0x3a]
        strh r0, [r2, #0x88]
        ldrh r0, [r3, #0x70]
        strh r0, [r2, #0xc2]
        ldrh r0, [r3, #0x72]
        strh r0, [r2, #0xc4]
        add  r3, r3, #4
        add  r2, r2, #4
        cmp  r3, ip
        bne  loop
        ldrh r2, [fp, #-0xb8]
        strh r2, [r4, #0x82]
        ldrh r3, [fp, #-0xb6]
        strh r3, [r4, #0x84]
        strh r2, [r4, #0xbe]
        strh r3, [r4, #0xc0]
        strh r2, [r4, #0xfa]
        strh r3, [r4, #0xfc]
        sub  sp, fp, #8
        pop  {{r4, fp, pc}}
    """, va)


def stub_matrix(va: int, mats_va: int, n: int) -> bytes:
    return _a(f"""
        ldrb r3, [r5, #{CTX_SLOT_OFF:#x}]
        sub  r3, r3, #1
        cmp  r3, #{n - 1}
        bhi  done
        push {{r0, r1, r2}}
        movw r0, #{mats_va & 0xFFFF:#x}
        movt r0, #{mats_va >> 16:#x}
        add  r3, r3, r3, lsl #2
        add  r0, r0, r3, lsl #2
        sub  r1, fp, #0x6c
        add  r2, r1, #72
    loop:
        ldrsh r3, [r0], #2
        str  r3, [r1], #4
        asr  r3, r3, #31
        str  r3, [r1], #4
        cmp  r1, r2
        bne  loop
        pop  {{r0, r1, r2}}
    done:
        ldrb r3, [r5, #0x46]
        bx   lr
    """, va)


CAL_FN = 0x00CE35F4                # u16 param read: r0 = id -> r0 = value
SWB_END = 0x01679534               # common exit of Switch A/B handlers


def trampolines(n: int, t_preset: int, t_calb: int, t_exif: int) -> list[tuple[int, int, callable, str]]:
    """(site, stock_target, asm-builder(va)->bytes, why). Per-slot tables:
    t_preset: u8[n]; t_calb: u16[n] Switch B param id; t_exif: {u16 value, u16 probe id}[n]."""
    last = n - 1
    sl = CTX_SLOT_OFF - CTX_PRESET_OFF
    t = []
    t.append((MODE_JUMP, None, lambda va: _a(f"""
        str  fp, [sp, #-4]!
        add  fp, sp, #0
        mov  r3, #0
        strb r3, [r0, #{sl:#x}]
        b    {MODE_JUMP_BODY:#x}
    """, va), "mode_jump entry: clear ctx[+0x91]"))
    t.append((MODE_JUMP_DEFAULT_SITE, MODE_JUMP_DEFAULT, lambda va: _a(f"""
        sub  r2, r1, #{FIRST_MODE - 1}
        cmp  r2, #{last}
        bhi  {MODE_JUMP_DEFAULT:#x}
        add  r3, r2, #1
        strb r3, [r0, #{sl:#x}]
        movw ip, #{t_preset & 0xFFFF:#x}
        movt ip, #{t_preset >> 16:#x}
        ldrb r3, [ip, r2]
        b    {MODE_JUMP_STORE:#x}
    """, va), f"mode_jump default: mode {FIRST_MODE}.. -> per-slot preset, slot"))

    def sw(site, dflt, hit, bias, why):
        t.append((site, dflt, lambda va: _a(f"""
            sub  r2, r3, #{bias}
            cmp  r2, #{last}
            bls  {hit:#x}
            b    {dflt:#x}
        """, va), why))

    sw(0x016793A8, 0x01679434, 0x016793F4, FIRST_MODE, "Switch A cal -> F002")
    t.append((0x0167944C, 0x01679528, lambda va: _a(f"""
        sub  r2, r3, #{FIRST_MODE}
        cmp  r2, #{last}
        bhi  0x1679528
        movw ip, #{t_calb & 0xFFFF:#x}
        movt ip, #{t_calb >> 16:#x}
        lsl  r2, r2, #1
        ldrh r0, [ip, r2]
        bl   {CAL_FN:#x}
        strh r0, [r5, #8]
        b    {SWB_END:#x}
    """, va), "Switch B cal -> per-slot param id"))
    sw(0x016C7BD8, 0x016C7C20, 0x016C7C70, FIRST_MODE - 1, "Switch C EXIF color -> colour group")
    sw(0x016C8AA4, 0x016C8C48, 0x016C8AF8, FIRST_MODE, "Switch D EXIF tone -> PROVIA/PN/CC group")
    t.append((0x016C912C, 0x016C9174, lambda va: _a(f"""
        sub  r2, r3, #{FIRST_MODE - 1}
        cmp  r2, #{last}
        bhi  0x16c9174
        movw ip, #{t_exif & 0xFFFF:#x}
        movt ip, #{t_exif >> 16:#x}
        add  ip, ip, r2, lsl #2
        push {{r1, r2, r3, lr}}
        ldrh r0, [ip, #2]
        cmp  r0, #0
        ldrheq r0, [ip]
        beq  out
        bl   {CAL_FN:#x}
    out:
        pop  {{r1, r2, r3, lr}}
        b    0x16c91c0
    """, va), "Switch E MakerNote FilmMode per slot (or probe param)"))
    t.append((0x016E10A8, 0x016E11A8, lambda va: _a(f"""
        sub  r2, r3, #{FIRST_MODE}
        cmp  r2, #{last}
        bhi  0x16e11a8
        sub  r3, r3, #{-DEV_OF_MODE}
        str  r3, [r4, #0x21d]
        b    0x16e11c8
    """, va), "Switch F SetDevelopPara mode -> dev = mode-3"))
    first_dev = FIRST_MODE + DEV_OF_MODE
    t.append((0x016E18B4, 0x016E19A8, lambda va: _a(f"""
        sub  r2, r3, #{first_dev - 1}
        cmp  r2, #{last}
        bhi  0x16e19a8
        add  r3, r3, #{1 - DEV_OF_MODE}
        strb r3, [r4, #5]
        b    0x16e19c8
    """, va), "Switch G GetDevelopParaFsim dev -> mode"))
    return t


# preset 1 aux tables -> PRO Neg Std column (preset 6)
AUX_PATCHES = [(0x0196C510 + 2, 0xF021, 0xF023, "aux 0x196C510[1]")]
for _base, _rows in ((0x0196B860, (0xF4D7, 0xF4E1, 0xF4F5, 0xF4EB, 0xF509)),
                     (0x0196B720, (0xF4D7, 0xF4E1, 0xF4FF, 0xF4EB, 0xF513))):
    for _r, _old in enumerate(_rows):
        AUX_PATCHES.append((_base + _r * 28 + 2, _old, _old + 2, f"aux 0x{_base:X}[{_r}][1]"))

LV_ENTRY_PATCHES = [  # (offset, stock, new)
    (0x08, 0xE24DD044, 0xE24DD0B4),
    (0x10, 0xE24B1044, 0xE24B10B4),
    (0x14, 0xE24B2046, 0xE24B20B6),
    (0x18, 0xE24B3048, 0xE24B30B8),
    (0x20, 0xE24B0044, 0xE24B00B4),
    (0x24, 0xE24B1046, 0xE24B10B6),
    (0x28, 0xE24B2048, 0xE24B20B8),
]


def enc_ldrh(rd: int, rn: int, off: int) -> int:
    return 0xE1D000B0 | (rn << 16) | (rd << 12) | ((off & 0xF0) << 4) | (off & 0xF)


def install(img: Image, code: Allocator, films: list[dict]) -> dict:
    n = len(films)
    curves = b"".join(struct.pack("<28H", *ch) for f in films for ch in f["curves_rgb"])
    mats = b"".join(struct.pack("<9hH", *f["matrix_q10"], 0) for f in films)
    curves_va = code.alloc(curves, "curves 3x28 u16 per film")
    mats_va = code.alloc(mats, "matrices 9 s16 Q10 per film")
    presets = bytes(f.get("preset", PRESET_SAFE) for f in films)
    calb = struct.pack(f"<{n}H", *[f.get("calib_b", 0xF006) for f in films])
    exif = b"".join(struct.pack("<HH", f.get("exif", 0x800), f.get("exif_probe", 0)) for f in films)
    t_preset = code.alloc(presets, "per-slot preset u8", align=4)
    t_calb = code.alloc(calb, "per-slot Switch B param id u16", align=4)
    t_exif = code.alloc(exif, "per-slot FilmMode u16 + probe id u16", align=4)

    def place(builder, why):
        va = (code.cur + 15) & ~15
        blob = builder(va)
        got = code.alloc(blob, why)
        assert got == va, (hex(got), hex(va))
        return va, len(blob)

    out = {"curves": curves_va, "matrices": mats_va}
    out["curve_3ch"], _ = place(lambda va: stub_curve_3ch(va, curves_va, n), "stub curve_3ch")
    out["still_3ch"], _ = place(lambda va: stub_still_copy_3ch(va, out["curve_3ch"]), "stub still_copy_3ch")
    out["matrix"], _ = place(lambda va: stub_matrix(va, mats_va, n), "stub matrix")

    # hook sites
    img.patch_u32(STILL_CURVE_COPY, 0xE92D4830, branch(STILL_CURVE_COPY, out["still_3ch"]), "still copy -> 3ch stub")
    img.patch_u32(MATRIX_HOOK, 0xE5D53046, branch(MATRIX_HOOK, out["matrix"], link=True), "matrix hook")
    for off, old, new in LV_ENTRY_PATCHES:
        img.patch_u32(LV_CURVE_ENTRY + off, old, new, f"LV entry +0x{off:X} frame 0x44->0xB4")
    bl_at = LV_CURVE_ENTRY + 0x1C
    img.patch_u32(bl_at, branch(bl_at, BUILD_CURVE_1CH, link=True), branch(bl_at, out["curve_3ch"], link=True),
                  "LV bl -> curve_3ch")
    ch1 = [240 + i * 8 for i in range(28)]
    ch2 = [464 + i * 8 for i in range(15)] + [588 + i * 12 for i in range(13)]
    for ch, (offs, base) in enumerate(((ch1, 0x38), (ch2, 0x70)), start=1):
        for i, rel in enumerate(offs):
            rd = 4 if (ch == 2 and 14 <= i <= 26) else 12
            img.patch_u32(LV_CURVE_PACK + rel, enc_ldrh(rd, 0, i * 2), enc_ldrh(rd, 0, base + i * 2),
                          f"LV pack ch{ch}[{i}]")

    tr = []
    for site, dflt, builder, why in trampolines(n, t_preset, t_calb, t_exif):
        va, size = place(builder, f"tramp {why}")
        old = 0xE52DB004 if dflt is None else branch(site, dflt)
        img.patch_u32(site, old, branch(site, va), why)
        tr.append({"site": f"0x{site:08X}", "tramp": f"0x{va:08X}", "why": why})
    out["trampolines"] = tr

    out.update(t_preset=t_preset, t_calb=t_calb, t_exif=t_exif)
    for va, old, new, why in (AUX_PATCHES if PRESET_SAFE in presets else []):
        img.patch_bytes(va, struct.pack("<H", old), struct.pack("<H", new), why + " -> PRO Neg Std")
    return {k: (f"0x{v:08X}" if isinstance(v, int) else v) for k, v in out.items()}
