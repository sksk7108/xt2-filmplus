# FB-1 test card — FX Blue imaging only (fixed STRONG)

Build: `python tools/build_films.py --layout fxb1` -> `build/films_v4_fxb1`
ffboot.bin sha256 = f155d00a09cc8d98e342c6dc75b0c996e3355d958fe7d834ef289b1de61e67f1 (234 changes)
= films_v3_icons (camera-proven) + 3 changes:
- FX Blue deltas (weak/strong, 2x20 B) at 0x190BE40 (s6_text)
- new matrix stub at 0x190BE70 (228 B, s6_text): film-slot matrix (same as before) + FX Blue STRONG delta
- matrix hook 0x156FCEC: `bl` re-pointed from the old stub to the new one (old stub left in place, dead)

Why it ports: X-T2 matrix loader 0x156FAD8 == X-H1 0x1756A90 (334 insns, same ctx fields).
Deltas = X-H1 Ultimate stage_c.ccfxb (Q10, each row sums to 0 -> neutral grey unchanged).

Applied to: every colour film except PRO Neg. Hi / CLASSIC CHROME (stock presets 7/8, X-H1 rule);
CLASSIC Neg. and NC Warm (new slots) DO get it. Skipped: B&W/Sepia (preset 2/3), ACROS (10..13),
[ctx+0x51]==0, [ctx+0x144]==1.
Unicorn check: presets 0/1 + slots 1/2 -> STRONG delta; presets 2/7/8/11 (slot 0) and the two
ctx flags -> untouched.

## What to test (same scene, compare with the films_v3_icons card)
1. PROVIA / Velvia / ASTIA / PRO Neg. Std, CLASSIC Neg., NC Warm: blues (sky) deeper/darker in
   live view AND JPEG; neutral grey / white must not shift.
2. CLASSIC CHROME, PRO Neg. Hi: identical to v3.
3. B&W / Sepia / ACROS: identical to v3 (no tint).
4. In-camera RAW conversion of an old RAF with a colour film: also gets FX Blue (expected).

## Next (FB-2)
Menu item FX Blue OFF/WEAK/STRONG in IQ menu + C1-C7, NVRAM byte, cap/conv tables (X-H1:
item 0x039, Main +0xF21, C1-C7 +0x95; X-T2 equivalents still to be mapped).
