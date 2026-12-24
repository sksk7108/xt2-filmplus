"""fn_fxblue.py — FX Blue as an Fn-button function (X-T2 4.41); replaces "PLAYBACK" (notes/fn_fxblue.md).

Stock path for GRAIN on an Fn button (internal value 0x2E):
  key handler -> 0x14FD278 (65-way on internal value, JT @0x14FD2AC) -> 0x14FE21C -> 0x1537CD0
  0x1537CD0: v-1 -> 63-way JT @0x1537D04, grain case `mov r0,#0xa` -> 0x1537F20 `bl 0x1533DF4`
  0x1533DF4(type) -> 0xBF7B88(0x1F, 1, type): menu app opens standalone root `type` (0xA = grain, node 0xE963BC)
  root getter 0xBF6014(type) scans (type,node) pairs @0xEAE108.

Patch:
  * Fn list row 37 (menu key 0x3A, internal 0x34 = PLAYBACK): name -> FX Blue title (icon kept for now).
  * 0x14FD278 JT[0x34] -> 0x14FE21C (the grain/film path instead of the PLAYBACK key emulation).
  * 0x1537CD0 JT[0x34-1] -> stub: flag = 1; type 0xA.   JT[0x2E-1] -> stub: flag = 0; type 0xA.
  * 0xBF6014 entry -> hook: type 0xA && flag -> return FX Blue standalone root (clone of 0xE963BC, item 0x33).
  flag: 1 byte in section-5 BSS (unused cursor slot of type 0xDD); hook + popup tables in section 5
  (0xBF6014 runs at boot from section 5; v6-g hook in s7 and v6-h hook in s6 both gave a black screen).
"""
from __future__ import annotations

import struct

from fwimage import Image, assemble, branch

NA = 0x7FFFFFFE
FN_LIST_VAL, FN_LIST_DISP = 0x00E945C4, 0x00EE4264      # Fn function list node 0xEE9A30 (item 0x1F3)
FN_LIST_NODE = 0x00EE9A30
FN_ROW, FN_KEY = 36, 0x3A                                 # 0-based row 37 = PLAYBACK
FN_CAP = 0x00E88854                                       # item 0x1F3 cap: row k word0 = internal value
INT_PLAY, INT_GRAIN = 0x34, 0x2E

DISP_JT = 0x014FD2AC                                      # 0x14FD278: cmp r0,#0x40 @0x14FD2A0
DISP_JT_N = 0x41
DISP_PLAY_STOCK, DISP_GRAIN_PATH = 0x014FDC28, 0x014FE21C

TYPE_JT = 0x01537D04                                      # 0x1537CD0: sub r0,#1; cmp r0,#0x3e @0x1537CF8
TYPE_JT_N = 0x3F
TYPE_PLAY_STOCK, TYPE_GRAIN_STOCK = 0x01537E00, 0x01537F04   # mov r0,#4 / mov r0,#0xa
TYPE_COMMON = 0x01537F20                                  # bl 0x1533DF4 ; pop {fp,pc}

ROOT_GET = 0x00BF6014                                     # str fp,[sp,#-4]! ; add fp,sp,#0 ; ...
GRAIN_ROOT, GRAIN_TYPE = 0x00E963BC, 0xA
FXB_ITEM = 0x33
FLAG_VA = 0x01180A4C                                      # 0x11802C0 + 0x418 + 4*0xDD: cursor slot of unused type 0xDD
FXB_NODE_ID = 0x2BE                                       # fxb_menu uses 0x2BC/0x2BD (stock max 0x2B7)


def _expect(img: Image, a: int, v: int, what: str):
    if img.u32(a) != v:
        raise SystemExit(f"fn_fxblue: {what} @0x{a:X} = 0x{img.u32(a):08X}, expected 0x{v:08X}")


def install(img: Image, hook_code, code, data, title: int, labels: tuple[int, int, int],
            root_hook: bool = True) -> dict:
    """hook_code: executable SECTION-5 cave (the root getter is section-5 code; v6-g/h hooks in s7/s6 = black screen);
    code: executable cave for the Fn-press stubs; data: SECTION-5 data cave(s) for the popup tables.
    title: msg id for the FX Blue title; labels: msg ids (STRONG, WEAK, OFF).
    root_hook=False: diagnostic build, everything except the 0xBF6014 entry branch (hook code is written but
    never reached, so the Fn "FX Blue" key opens the grain popup)."""
    rep: dict = {}
    # ---- checks (stock layout as mapped)
    _expect(img, FN_LIST_NODE + 0x10, FN_LIST_VAL, "Fn list val")
    _expect(img, FN_LIST_NODE + 0x14, FN_LIST_DISP, "Fn list disp")
    _expect(img, FN_LIST_VAL + 8 * FN_ROW, FN_KEY, "Fn row 37 key")
    _expect(img, FN_CAP + 16 * FN_KEY, INT_PLAY, "cap[0x3A] internal")
    _expect(img, FN_CAP + 16 * 0x33, INT_GRAIN, "cap[0x33] internal")
    _expect(img, 0x014FD2A0, 0xE3500040, "0x14FD278 cmp")
    _expect(img, DISP_JT + 4 * INT_PLAY, DISP_PLAY_STOCK, "0x14FD278 JT[0x34]")
    _expect(img, DISP_JT + 4 * INT_GRAIN, DISP_GRAIN_PATH, "0x14FD278 JT[0x2E]")
    _expect(img, 0x01537CF8, 0xE350003E, "0x1537CD0 cmp")
    _expect(img, TYPE_JT + 4 * (INT_PLAY - 1), TYPE_PLAY_STOCK, "0x1537CD0 JT[0x33]")
    _expect(img, TYPE_JT + 4 * (INT_GRAIN - 1), TYPE_GRAIN_STOCK, "0x1537CD0 JT[0x2D]")
    _expect(img, TYPE_GRAIN_STOCK, 0xE3A0000A, "grain case mov r0,#0xa")
    _expect(img, TYPE_COMMON, branch(TYPE_COMMON, 0x01533DF4, link=True), "bl 0x1533DF4")
    _expect(img, ROOT_GET, 0xE52DB004, "root getter push fp")
    _expect(img, ROOT_GET + 4, 0xE28DB000, "root getter add fp")
    _expect(img, GRAIN_ROOT, (0x2A << 16) | 0x020A, "grain standalone root item")
    _expect(img, GRAIN_ROOT + 0x18, GRAIN_TYPE, "grain standalone root id")

    # flag slot = cursor word of type 0xDD in 0x11802C0[+0x418]; must stay unused (no root for type 0xDD)
    a = 0x00EAE108
    while img.u32(a + 4):
        if img.u32(a) & 0xFF == 0xDD:
            raise SystemExit("fn_fxblue: root type 0xDD exists, flag slot not free")
        a += 8
    # ---- FX Blue standalone root (clone of the grain popup root)
    gval, gdisp = img.u32(GRAIN_ROOT + 0x10), img.u32(GRAIN_ROOT + 0x14)
    if [img.u32(gval + 8 * i) for i in range(4)] != [0, 1, 2, NA]:
        raise SystemExit("fn_fxblue: grain popup keys not 0/1/2")
    val = struct.pack("<10I", 2, 0, 1, 0, 0, 0, NA, 0, 0, 0)      # FX Blue UI keys: 2 STRONG, 1 WEAK, 0 OFF
    rows = [bytearray(img.bytes_at(gdisp + 48 * i, 48)) for i in range(3)]   # grain row 0 = STRONG ... 2 = OFF
    for r, lab in zip(rows, labels):
        struct.pack_into("<I", r, 0, title)
        struct.pack_into("<I", r, 8, lab)
    disp = b"".join(rows) + img.bytes_at(gdisp + 144, 48)
    vva = data.alloc(val, "FXB popup val 2/1/0", align=4)
    dva = data.alloc(disp, "FXB popup disp (clone of grain popup)", align=4)
    n = bytearray(img.bytes_at(GRAIN_ROOT, 32))
    struct.pack_into("<I", n, 0, (FXB_ITEM << 16) | 0x020A)
    struct.pack_into("<I", n, 0x10, vva)
    struct.pack_into("<I", n, 0x14, dva)
    struct.pack_into("<I", n, 0x18, FXB_NODE_ID)
    nva = data.alloc(bytes(n), "FXB popup root node", align=4)
    flag = FLAG_VA

    # ---- boot-safe root-getter hook (section 5; flag in section-5 BSS, zeroed at boot by 0xB51DA0's memset)
    hva = hook_code.alloc(bytes(40), "FXB root hook (placeholder)", align=4)
    hsrc = f"""
        cmp r0, #{GRAIN_TYPE}
        movweq ip, #{flag & 0xFFFF:#x}
        movteq ip, #{flag >> 16:#x}
        ldrbeq ip, [ip]
        cmpeq ip, #1
        movweq r0, #{nva & 0xFFFF:#x}
        movteq r0, #{nva >> 16:#x}
        bxeq lr
        str fp, [sp, #-4]!
        b {ROOT_GET + 4:#x}
    """
    hblob = assemble(hsrc, hva)
    if len(hblob) != 40:
        raise SystemExit(f"fn_fxblue: unexpected hook size {len(hblob)}")
    img.patch_bytes(hva, bytes(40), hblob, "FXB root hook: type 0xA && flag==1 -> FX Blue root")
    hook = hva
    # ---- Fn-press stubs (run only after boot -> section 7 is fine)
    sva = code.alloc(bytes(32), "FXB Fn stubs (placeholder)", align=4)
    src = f"""
    fxb:
        mov r2, #1
        b common
    grain:
        mov r2, #0
    common:
        movw r3, #{flag & 0xFFFF:#x}
        movt r3, #{flag >> 16:#x}
        strb r2, [r3]
        mov r0, #{GRAIN_TYPE}
        b {TYPE_COMMON:#x}
    """
    blob = assemble(src, sva)
    if len(blob) != 8 * 4:
        raise SystemExit(f"fn_fxblue: unexpected stub size {len(blob)}")
    img.patch_bytes(sva, bytes(32), blob, "FXB Fn stubs: fxb (flag 1) / grain (flag 0) -> type 0xA")
    fxb, grain = sva, sva + 2 * 4

    # ---- patches
    if root_hook:   # False = diagnostic build: everything but the root hook
        img.patch_u32(ROOT_GET, 0xE52DB004, branch(ROOT_GET, hook), "root getter -> FXB hook")
    img.patch_u32(TYPE_JT + 4 * (INT_PLAY - 1), TYPE_PLAY_STOCK, fxb, "Fn type JT[0x34] -> FXB stub")
    img.patch_u32(TYPE_JT + 4 * (INT_GRAIN - 1), TYPE_GRAIN_STOCK, grain, "Fn type JT[0x2E] -> grain stub (flag 0)")
    img.patch_u32(DISP_JT + 4 * INT_PLAY, DISP_PLAY_STOCK, DISP_GRAIN_PATH, "Fn dispatch JT[0x34] -> grain path")
    name_at = FN_LIST_DISP + 48 * FN_ROW + 8
    img.patch_u32(name_at, img.u32(name_at), title, "Fn list row 37 name -> FX Blue")

    rep.update(stubs=f"0x{sva:X}", hook=f"0x{hook:X}", fxb=f"0x{fxb:X}", grain=f"0x{grain:X}",
               flag=f"0x{flag:X}", node=f"0x{nva:X}", val=f"0x{vva:X}", disp=f"0x{dva:X}",
               fn_row_icon=f"0x{img.u32(FN_LIST_DISP + 48 * FN_ROW + 4):X}")
    return rep
