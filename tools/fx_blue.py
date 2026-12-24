"""fx_blue.py — Color Chrome FX Blue for X-T2 4.41 (port of X-H1 Ultimate Stage C, matrix part).

The matrix loader 0x156FAD8 is byte-for-byte the X-H1 2.15 one (0x1756A90: same 334 insns, same
ctx fields), so the X-H1 matrix hook logic ports 1:1. After the 9 calibration Q10 values (s64 at
fp-0x6c..fp-0x2c) are loaded (and replaced for new film slots), a white-point-preserving 3x3
delta (every row sums to 0) is added. X-H1 config ships B-curve deltas = 0, so no curve hook.

Skipped (X-H1 rules): [ctx+0x51]==0, [ctx+0x144]==1, preset 2/3 (B&W/Sepia), 10..13 (ACROS);
presets 7/8 (PRO Neg. Hi / CLASSIC CHROME) only for stock films — new film slots (ctx+0x91 != 0)
are not bypassed (CLASSIC Neg. is built on preset 8).

Level source: ("const", 0|1|2) for the FB-1 test card, ("mem", va) for a setting byte (FB-2).
"""
from __future__ import annotations

import struct

from film_stubs import CTX_PRESET_OFF, CTX_SLOT_OFF, MATRIX_HOOK, _a
from fwimage import Image, branch

# X-H1 Ultimate xh1_ultimate_config.json stage_c.ccfxb (camera-tuned there). Q10, rows sum to 0.
WEAK = [24, 10, -34, 10, 28, -38, -20, -14, 34]
STRONG = [48, 20, -68, 20, 56, -76, -40, -28, 68]
BYPASS_PRESETS = (7, 8)


def stub(va: int, film_mats_va: int, n: int, fxb_mats_va: int, level_src: tuple) -> str:
    if level_src[0] == "const":
        get_level = f"mov r3, #{int(level_src[1])}"
    else:
        a = level_src[1]
        get_level = f"movw r4, #{a & 0xFFFF:#x}\n        movt r4, #{a >> 16:#x}\n        ldrb r3, [r4]"
    return f"""
        push {{r0, r1, r2, r3, r4, ip}}
        ldrb r3, [r5, #{CTX_SLOT_OFF:#x}]
        sub  r3, r3, #1
        cmp  r3, #{n - 1}
        bhi  after_film
        movw r0, #{film_mats_va & 0xFFFF:#x}
        movt r0, #{film_mats_va >> 16:#x}
        add  r3, r3, r3, lsl #2
        add  r0, r0, r3, lsl #2
        sub  r1, fp, #0x6c
        add  r2, r1, #72
    floop:
        ldrsh r3, [r0], #2
        str  r3, [r1], #4
        asr  r3, r3, #31
        str  r3, [r1], #4
        cmp  r1, r2
        bne  floop
    after_film:
        ldrb r3, [r5, #0x51]
        cmp  r3, #0
        beq  done
        ldrb r3, [r5, #0x144]
        cmp  r3, #1
        beq  done
        ldrb r3, [r5, #{CTX_PRESET_OFF:#x}]
        sub  r2, r3, #2
        cmp  r2, #1
        bls  done
        sub  r2, r3, #10
        cmp  r2, #3
        bls  done
        ldrb r2, [r5, #{CTX_SLOT_OFF:#x}]
        cmp  r2, #0
        bne  level
        sub  r2, r3, #{BYPASS_PRESETS[0]}
        cmp  r2, #{len(BYPASS_PRESETS) - 1}
        bls  done
    level:
        {get_level}
        sub  r3, r3, #1
        cmp  r3, #1
        bhi  done
        movw r0, #{fxb_mats_va & 0xFFFF:#x}
        movt r0, #{fxb_mats_va >> 16:#x}
        add  r3, r3, r3, lsl #2
        add  r0, r0, r3, lsl #2
        sub  r1, fp, #0x6c
        add  r2, r1, #72
    xloop:
        ldrsh r3, [r0], #2
        ldr  ip, [r1]
        add  ip, ip, r3
        str  ip, [r1], #4
        asr  ip, ip, #31
        str  ip, [r1], #4
        cmp  r1, r2
        bne  xloop
    done:
        pop  {{r0, r1, r2, r3, r4, ip}}
        ldrb r3, [r5, #0x46]
        bx   lr
    """


def install(img: Image, code, data, film_stubs_rep: dict, n: int, level_src: tuple,
            weak=WEAK, strong=STRONG) -> dict:
    """Re-point the matrix hook (currently `bl` to film_stubs' matrix stub) to the FX Blue stub."""
    for m in (weak, strong):
        assert len(m) == 9 and all(sum(m[r * 3:r * 3 + 3]) == 0 for r in range(3)), "rows must sum to 0"
    film_mats = int(film_stubs_rep["matrices"], 16)
    old_stub = int(film_stubs_rep["matrix"], 16)
    mats_va = data.alloc(struct.pack("<9hH", *weak, 0) + struct.pack("<9hH", *strong, 0),
                         "FX Blue deltas weak/strong 9 s16 Q10 (+pad)", align=4)
    va = (code.cur + 15) & ~15
    blob = _a(stub(va, film_mats, n, mats_va, level_src), va)
    got = code.alloc(blob, f"stub matrix + FX Blue ({level_src[0]})")
    assert got == va
    img.patch_u32(MATRIX_HOOK, branch(MATRIX_HOOK, old_stub, link=True), branch(MATRIX_HOOK, va, link=True),
                  "matrix hook -> film + FX Blue stub")
    return {"stub": f"0x{va:X}", "len": len(blob), "deltas": f"0x{mats_va:X}",
            "level_src": [level_src[0], level_src[1] if isinstance(level_src[1], int) and level_src[0] == "const"
                          else f"0x{level_src[1]:X}"]}
