"""fxb_menu.py — FX Blue as a real setting on X-T2 4.41 (port of X-H1 Ultimate Stage C seg0 part).

Setting item 0x33 (free in ConvIndex, NVRAM read/write switches, CapTableIndex and every menu node).
Values: 0 = OFF, 1 = WEAK, 2 = STRONG (menu order STRONG / WEAK / OFF, like GRAIN EFFECT).

X-T2 maps (2026-12-15, all cross-checked against the GRAIN EFFECT item 0x2A):
  ConvTable index      0xF99E5C  u32[item]        (grain 0x2A -> 0xE8AFE4 == X-H1 grain conv)
  NVRAM read switch    0xBEB9BC  ldrls pc,[pc,r2,lsl#2], table 0xBEB9C4, default 0xBF38EC
  NVRAM write switch   0xBBD75C  table 0xBBD764, default 0xBEB1E4, common tail 0xBEB928
  NVRAM main 0x119287C, bank stride 0x1724, shadow 0xFFD0A0; C1-C7 profiles main+0xF44+slot*0x100
    (journal record 0x100 B each, 0xBBC758); profile length table 0xF99D98, current [5] 0xF99DAC = 0x80
    -> 0x81; name at profile +0x62..+0x7B (0xBBCED8), so FX Blue = profile +0x80 (ROM default 0)
  Main byte main+0xF40 (no code ref; X-H1 uses the same spot, main+0xF20, before its profiles)
  C1-C7 copy (0xBF5400..): grain getter->setter then `str r6,[sp]` @0xBF54A8 = COPY_HOOK
  C1-C7 whitelist 0xE7E590 (13 u16, sole user 0xBBC9E4, `add r1,r3,#0x18` @0xBBC9FC) -> extended
    in place (next table starts 0xE7E5AC; the loop never reads the terminator slot)
  CapTableIndex 0xE7C50C (195 x 8 B + 8 B end, 18 movw/movt refs, no other refs) -> relocated;
    the old block is zeroed and reused as a data cave for the IQ menu tables
  Menus (node: +0 item<<16|sub, +4 type, +0xC parent, +0x10 val, +0x14 disp, +0x18 id):
    IQ menu       0xEB53BC (18 rows; grain key 0xCE, node 0xEE2678)
    C1-C7 edit    0xECBDEC (13 rows; grain key 4,   node 0xEE414C)
    (My Menu candidate list 0xEE9C14, 62 rows, not touched)
"""
from __future__ import annotations

import struct

import fwimage as fw
import resources as rs
from film_stubs import _a
from fwimage import Allocator, Image, branch

ITEM = 0x33
NA = 0x7FFFFFFE
CONV_INDEX = 0x00F99E5C
NV_READ_TBL, NV_READ_DEFAULT = 0x00BEB9C4, 0x00BF38EC
NV_WRITE_TBL, NV_WRITE_DEFAULT, NV_WRITE_TAIL = 0x00BBD764, 0x00BEB1E4, 0x00BEB928
NV_MAIN, NV_SHADOW, NV_STRIDE = 0x0119287C, 0x00FFD0A0, 0x1724
PROFILE_OFF = 0xF44
MAIN_OFF = 0xF40
C17_OFF = PROFILE_OFF + 0x80            # profile +0x80
PROFILE_LEN_CUR = 0x00F99DAC            # 0x80 -> 0x81
READ_FN, WRITE_FN = 0x00BEB9A8, 0x00BBD728
COPY_HOOK = 0x00BF54A8                  # str r6, [sp]
WL, WL_N, WL_ADD = 0x00E7E590, 13, 0x00BBC9FC
CAPIDX, CAPIDX_END = 0x00E7C50C, 0x00E7CB24     # end = 8 B zero terminator
CAP_REFS = [0xBF60F8, 0xBF610C, 0xBF611C, 0xBF6144, 0xBF62F4, 0xBF6308, 0xBF6318, 0xBF6340, 0xBF6480,
            0xBF6494, 0xBF64A4, 0xBF64CC, 0xBF667C, 0xBF6690, 0xBF66A0, 0xBF67B0, 0xBF67C4, 0xBF67D4]
GRAIN_ITEM, GRAIN_CAP = 0x2A, 0x00E7E560
IQ_MENU, IQ_GRAIN_KEY, IQ_GRAIN_NODE = 0x00EB53BC, 0xCE, 0x00EE2678
C17_MENU, C17_GRAIN_KEY, C17_GRAIN_NODE = 0x00ECBDEC, 0x4, 0x00EE414C
IQ_KEY = 0x103                          # never used as a menu key anywhere in 4.41
C17_KEY = 0xD                           # C1-C7 menu keys are local 0..0xC
NODE_ID_IQ, NODE_ID_C17 = 0x2BC, 0x2BD  # stock max node id 0x2B7
MSG_GRAIN_TITLE, MSG_GRAIN_HELP = 0x5EF, 0x5F0
IQ_TITLE_WORD, C17_TITLE_WORD = 1, 2    # parent disp row word that holds the item title

# UI-layer current-value getter (what the submenu cursor / row value uses), 2026-12-15:
#   0x15568D8(.., item=r3) switch: item 0x33 is in the stock "UI-local item" group
#   (`cmp r4,#0x33; beq 0x1556D50` @0x1556974/78) that skips the real value and only reads the
#   UI cache -> cursor always fell back to row 0 (STRONG). Default path calls 0x1552764(item),
#   a jump table on item-0xB @0x1552790 (default 0x1556860); GRAIN 0x2A has its own case
#   0x1553E74: 0xB52564(0x2A, [0x119F25C+0x522], 3, 0) -> [fp,#-0x28]; b 0x155689C.
UI_LOCAL_BEQ, UI_LOCAL_BEQ_OLD = 0x01556978, 0x0A0000F4     # beq #0x1556d50 -> nop
UI_VAL_JT, UI_VAL_JT_DEFAULT = 0x01552790, 0x01556860
#   NOTE: 0xB52564(item, v, mode, 0) is a ConvTable lookup of a VALUE; GRAIN's [0x119F25C+0x522] is
#   GRAIN's own value, so the FX Blue case must fetch its value via 0xB510B8 like the default case.
UI_VAL_GET, UI_VAL_DONE, UI_NV_GET = 0x00B52564, 0x0155689C, 0x00B510B8

TITLE = "彩色FX蓝色"
# v6-c (user): English option names, no per-option description -> one shared empty help text.
LABEL = {2: "STRONG", 1: "WEAK", 0: "OFF"}
HELP_EMPTY = ""
MSG_GRAIN_LABEL = 0x5F3                  # GRAIN sub row 0 word[1] (STRONG label) -> props for our labels
MAIN_LEVEL_VA = NV_MAIN + MAIN_OFF       # what the imaging stub reads (bank 0, like X-H1)


def texts() -> list[tuple[str, tuple]]:
    """MSG_EXT entries to append (in this order): title, label STRONG, WEAK, OFF, empty help."""
    return ([(TITLE, rs_props(MSG_GRAIN_TITLE))] + [(LABEL[v], rs_props(MSG_GRAIN_LABEL)) for v in (2, 1, 0)]
            + [(HELP_EMPTY, rs_props(MSG_GRAIN_HELP))])


_PROPS_CACHE: dict[int, tuple] = {}


def rs_props(msg: int) -> tuple:
    return _PROPS_CACHE[msg]


def load_props(img: Image):
    for m in (MSG_GRAIN_TITLE, MSG_GRAIN_HELP, MSG_GRAIN_LABEL):
        _PROPS_CACHE[m] = struct.unpack_from("<5H", img.data, rs.MSG_PROPS + m * 10)


# ---------------------------------------------------------------------------------------------
def stub_read(va: int) -> bytes:
    """read case: r1 = bank, r2 = is_default, r3 = slot (0..6 = C1..C7, 7 = main) -> r0."""
    return _a(f"""
        cmp    r2, #1
        moveq  r0, #0
        popeq  {{r3, r4, fp, pc}}
        movw   r0, #{NV_MAIN & 0xFFFF:#x}
        movt   r0, #{NV_MAIN >> 16:#x}
        movw   r2, #{NV_STRIDE:#x}
        mla    r0, r2, r1, r0
        cmp    r3, #7
        ldrbeq r0, [r0, #{MAIN_OFF:#x}]
        addne  r0, r0, r3, lsl #8
        ldrbne r0, [r0, #{C17_OFF:#x}]
        cmp    r0, #2
        movhi  r0, #0
        pop    {{r3, r4, fp, pc}}
    """, va)


def stub_write(va: int) -> bytes:
    """write case: r4 = value, r5 = bank, r3 = r6 = slot (7 = main), r7 = is_reset -> tail."""
    return _a(f"""
        cmp    r7, #0
        movne  r4, #0
        cmp    r4, #2
        movhi  r4, #0
        cmp    r3, #7
        beq    main
        cmp    r5, #0
        bne    c17_store
        movw   r1, #{NV_SHADOW & 0xFFFF:#x}
        movt   r1, #{NV_SHADOW >> 16:#x}
        movw   r3, #{NV_MAIN & 0xFFFF:#x}
        movt   r3, #{NV_MAIN >> 16:#x}
        add    r1, r1, r6, lsl #8
        add    r3, r3, r6, lsl #8
        ldrb   r2, [r3, #{C17_OFF:#x}]
        strb   r2, [r1, #{C17_OFF:#x}]
    c17_store:
        movw   r3, #{NV_MAIN & 0xFFFF:#x}
        movt   r3, #{NV_MAIN >> 16:#x}
        movw   r2, #{NV_STRIDE:#x}
        mla    r3, r2, r5, r3
        add    r3, r3, r6, lsl #8
        strb   r4, [r3, #{C17_OFF:#x}]
        b      {NV_WRITE_TAIL:#x}
    main:
        cmp    r5, #0
        bne    main_store
        movw   r1, #{NV_SHADOW & 0xFFFF:#x}
        movt   r1, #{NV_SHADOW >> 16:#x}
        movw   r3, #{NV_MAIN & 0xFFFF:#x}
        movt   r3, #{NV_MAIN >> 16:#x}
        ldrb   r2, [r3, #{MAIN_OFF:#x}]
        strb   r2, [r1, #{MAIN_OFF:#x}]
    main_store:
        movw   r3, #{NV_MAIN & 0xFFFF:#x}
        movt   r3, #{NV_MAIN >> 16:#x}
        movw   r2, #{NV_STRIDE:#x}
        mla    r3, r2, r5, r3
        strb   r4, [r3, #{MAIN_OFF:#x}]
        b      {NV_WRITE_TAIL:#x}
    """, va)


def stub_copy(va: int) -> bytes:
    """C1-C7 copy: after the native grain getter->setter, do the same for FX Blue."""
    return _a(f"""
        push   {{r0, r1, r2, r3, r7, lr}}
        mov    r0, #{ITEM:#x}
        mov    r1, #0
        mov    r2, r6
        mov    r3, r5
        bl     {READ_FN:#x}
        mov    r1, r0
        mov    r0, #{ITEM:#x}
        mov    r2, #0
        mov    r3, r4
        bl     {WRITE_FN:#x}
        pop    {{r0, r1, r2, r3, r7, lr}}
        str    r6, [sp]
        b      {COPY_HOOK + 4:#x}
    """, va)


def stub_ui_value(va: int) -> bytes:
    """0x1552764 jump-table case for FX Blue = the stock default case without its final validity check:
    v = 0xB510B8(item, 0) (-> 0xBF4E84 -> NVRAM read dispatcher with the current slot = our read case),
    then 0xB52564(item, v, 1, 0) (-> 0xBF5E44 ConvTable lookup; FX Blue conv is the identity).
    (The GRAIN case passes GRAIN's own value [0x119F25C+0x522] with mode 3 — not usable here: v6-a bug.)"""
    return _a(f"""
        mov    r0, #{ITEM:#x}
        mov    r1, #0
        bl     {UI_NV_GET:#x}
        mov    r1, r0
        mov    r0, #{ITEM:#x}
        mov    r2, #1
        mov    r3, #0
        bl     {UI_VAL_GET:#x}
        str    r0, [fp, #-0x28]
        b      {UI_VAL_DONE:#x}
    """, va)


def _place(alloc, builder, why: str) -> int:
    va = (alloc.cur + 15) & ~15
    got = alloc.alloc(builder(va), why)
    assert got == va
    return va


def _vals(img: Image, va: int) -> tuple[list[tuple[int, int]], tuple[int, int]]:
    out = []
    while img.u32(va) != NA:
        out.append((img.u32(va), img.u32(va + 4)))
        va += 8
        if len(out) > 128:
            raise SystemExit(f"val table 0x{va:X}: no terminator")
    return out, (img.u32(va), img.u32(va + 4))


def _insert_parent(img: Image, alloc_val, alloc_disp, menu: int, anchor_key: int, key: int, node: int,
                   title_word: int, title: int, label: str) -> dict:
    val, disp = img.u32(menu + 0x10), img.u32(menu + 0x14)
    rows, term = _vals(img, val)
    drows = [img.bytes_at(disp + 48 * i, 48) for i in range(len(rows))]
    dterm = img.bytes_at(disp + 48 * len(rows), 48)
    if img.u32(disp + 48 * len(rows)) != 0xFFFFFFFF:
        raise SystemExit(f"{label}: disp terminator not where expected")
    keys = [k for k, _ in rows]
    if key in keys or keys.count(anchor_key) != 1:
        raise SystemExit(f"{label}: key clash / anchor not unique")
    i = keys.index(anchor_key) + 1
    r = bytearray(drows[i - 1])
    struct.pack_into("<I", r, title_word * 4, title)
    rows.insert(i, (key, node))
    drows.insert(i, bytes(r))
    nv = alloc_val.alloc(b"".join(struct.pack("<II", k, s) for k, s in rows) + struct.pack("<II", *term),
                         f"{label} val +FXB")
    nd = alloc_disp.alloc(b"".join(drows) + dterm, f"{label} disp +FXB")
    img.patch_u32(menu + 0x10, val, nv, f"{label} node val -> +FXB")
    img.patch_u32(menu + 0x14, disp, nd, f"{label} node disp -> +FXB")
    return {"menu": f"0x{menu:X}", "val": f"0x{nv:X}", "disp": f"0x{nd:X}", "index": i, "rows": len(rows)}


def install(img: Image, msg_ids: list[int], pools: dict, c: dict) -> dict:
    """msg_ids = ids of texts() (title, help S/W/O). c = cave roles:
    code_boot (NV read/write/C1-C7 copy: section 5, run at boot), code_ui (UI value case), data (ConvTable,
    section 5), iq_small / iq_val / iq_disp (IQ menu tables), c17_disp, c17_val, c17_small (C1-C7 sub disp + node).
    CapTableIndex gets the FXB entry in place (v6-j)."""
    title, l_strong, l_weak, l_off, h_empty = msg_ids
    rep: dict = {"item": hex(ITEM)}
    # --- freeness checks
    for what, a, want in (("conv", CONV_INDEX + 4 * ITEM, 0), ("nv read", NV_READ_TBL + 4 * (ITEM - 1), NV_READ_DEFAULT),
                          ("nv write", NV_WRITE_TBL + 4 * (ITEM - 1), NV_WRITE_DEFAULT)):
        if img.u32(a) != want:
            raise SystemExit(f"item {ITEM:#x} not free in {what}")
    # --- ConvTable (UI v -> bkup v, dev v+1; X-H1 conv_3level)
    conv = struct.pack("<16I", 0, NA, 0, 1, 1, NA, 1, 2, 2, NA, 2, 3, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF)
    # v6-j: everything section-5 boot code reaches (ConvIndex, NV read/write tables, C1-C7 copy) must live in
    # section 5 -- on a flash cold boot sections 6/7 are not loaded yet when NV settings are restored.
    conv_va = pools[c["data"]].alloc(conv, "FXB ConvTable OFF/WEAK/STRONG", align=4)
    img.patch_u32(CONV_INDEX + 4 * ITEM, 0, conv_va, f"Conv[{ITEM:#x}] FX Blue")
    # --- NVRAM read / write / C1-C7 copy
    r_va = _place(pools[c["code_boot"]], stub_read, "FXB NVRAM read case")
    cp_va = _place(pools[c["code_boot"]], stub_copy, "FXB C1-C7 copy")
    w_va = _place(pools[c["code_boot"]], stub_write, "FXB NVRAM write case")
    img.patch_u32(NV_READ_TBL + 4 * (ITEM - 1), NV_READ_DEFAULT, r_va, f"NV_R[{ITEM:#x}]")
    img.patch_u32(NV_WRITE_TBL + 4 * (ITEM - 1), NV_WRITE_DEFAULT, w_va, f"NV_W[{ITEM:#x}]")
    img.patch_u32(COPY_HOOK, 0xE58D6000, branch(COPY_HOOK, cp_va), "C1-C7 copy + FX Blue")
    img.patch_u32(PROFILE_LEN_CUR, 0x80, 0x81, "C1-C7 current profile length 0x80 -> 0x81 (+FX Blue)")
    rep.update(read=f"0x{r_va:X}", write=f"0x{w_va:X}", copy=f"0x{cp_va:X}")
    # --- UI current-value getter: real value instead of the UI-local cache (submenu cursor fix)
    jt = UI_VAL_JT + 4 * (ITEM - 0xB)
    if img.u32(0x01553E7C) != 0xE3A0002A or img.u32(UI_VAL_JT + 4 * (GRAIN_ITEM - 0xB)) != 0x01553E74:
        raise SystemExit("UI value getter grain case not as mapped")
    if img.u32(jt) != UI_VAL_JT_DEFAULT or img.u32(UI_LOCAL_BEQ - 4) != 0xE3540033:
        raise SystemExit(f"UI value getter: item {ITEM:#x} not as mapped")
    ui_va = _place(pools[c["code_ui"]], stub_ui_value, "FXB UI value case (grain clone)")   # JT is in s6
    img.patch_u32(jt, UI_VAL_JT_DEFAULT, ui_va, f"UI value JT[{ITEM:#x}] -> FXB case")
    img.patch_u32(UI_LOCAL_BEQ, UI_LOCAL_BEQ_OLD, 0xE1A00000, f"UI getter: {ITEM:#x} no longer a UI-local item")
    rep["ui_value"] = f"0x{ui_va:X}"
    # --- C1-C7 whitelist, in place
    wl = list(struct.unpack_from(f"<{WL_N + 1}H", img.data, WL))
    if wl[11] != GRAIN_ITEM or wl[12] != 0x47C or wl[13] != 0 or img.u32(WL_ADD) != 0xE2831018:
        raise SystemExit(f"whitelist not stock: {[hex(x) for x in wl]}")
    img.patch_bytes(WL + 24, struct.pack("<HH", 0x47C, 0), struct.pack("<HH", ITEM, 0x47C), "C1-C7 whitelist +FXB")
    img.patch_u32(WL_ADD, 0xE2831018, 0xE283101A, "C1-C7 whitelist scan +1 entry")
    # --- CapTableIndex: +FXB in place (v6-j). All 6 readers (0xBF60F8.. 0xBF67B0) stop when the NEXT entry's
    # pointer word (+4) is 0. The 8 zero bytes at CAPIDX_END take the FXB entry; the following stock cap table
    # (item 0x211, 0xE7CB2C = 04000000 00000000) then acts as terminator (its +4 word is 0). Nothing moves.
    if any(img.bytes_at(CAPIDX_END, 8)) or (CAPIDX_END - CAPIDX) != 195 * 8:
        raise SystemExit("CapTableIndex not as mapped")
    if img.u32(CAPIDX_END + 12) != 0:
        raise SystemExit("word after CapTableIndex end is not 0: in-place terminator trick invalid")
    if struct.unpack_from("<HBBI", img.data, 0xE7C7A4) != (GRAIN_ITEM, 0, 0, GRAIN_CAP):
        raise SystemExit("grain cap entry moved")
    img.patch_bytes(CAPIDX_END, bytes(8), struct.pack("<HBBI", ITEM, 0, 0, GRAIN_CAP),
                    "CapTableIndex +FXB in place (terminator = next table's zero word)")
    rep["capidx"] = f"0x{CAPIDX:X} (in place)"
    old = pools[c["iq_small"]]
    # --- sub tables (STRONG / WEAK / OFF) cloned from GRAIN
    sub_val = struct.pack("<8I", 2, 0, 1, 0, 0, 0, NA, 0)
    sv = old.alloc(sub_val, "FXB sub val 2/1/0", align=4)
    out = {}
    for label, gnode, menu, key, node_id, tw, anchor in (
            ("IQ", IQ_GRAIN_NODE, IQ_MENU, IQ_KEY, NODE_ID_IQ, IQ_TITLE_WORD, IQ_GRAIN_KEY),
            ("C17", C17_GRAIN_NODE, C17_MENU, C17_KEY, NODE_ID_C17, C17_TITLE_WORD, C17_GRAIN_KEY)):
        if img.u32(gnode) >> 16 != GRAIN_ITEM or img.u32(gnode + 0xC) != menu:
            raise SystemExit(f"{label}: grain node not as mapped")
        small = old if label == "IQ" else pools[c["c17_small"]]
        gdisp = img.u32(gnode + 0x14)
        rows = [bytearray(img.bytes_at(gdisp + 48 * i, 48)) for i in range(3)]
        for r, lab in zip(rows, (l_strong, l_weak, l_off)):
            # word[1] = value shown in the parent row, word[2] = text shown in the submenu row (v6-c: empty ->
            # blank submenu); v6-d: both STRONG/WEAK/OFF. h_empty stays allocated (unused) so ids don't shift.
            struct.pack_into("<II", r, 4, lab, lab)
        sd = small.alloc(b"".join(rows) + img.bytes_at(gdisp + 144, 48), f"FXB sub disp ({label})", align=4)
        n = bytearray(img.bytes_at(gnode, 32))
        struct.pack_into("<I", n, 0, (ITEM << 16) | (img.u32(gnode) & 0xFFFF))
        struct.pack_into("<I", n, 0x10, sv)
        struct.pack_into("<I", n, 0x14, sd)
        struct.pack_into("<I", n, 0x18, node_id)
        nva = small.alloc(bytes(n), f"FXB menu node ({label}, cloned from grain 0x{gnode:X})", align=4)
        if label == "IQ":
            out[label] = _insert_parent(img, pools[c["iq_val"]], pools[c["iq_disp"]], menu, anchor, key, nva, tw,
                                        title, "IQ menu")
        else:
            out[label] = _insert_parent(img, pools[c["c17_val"]], pools[c["c17_disp"]], menu, anchor, key, nva, tw,
                                        title, "C1-C7 edit menu")
        out[label].update(node=f"0x{nva:X}", sub_disp=f"0x{sd:X}")
    rep["menus"] = out
    rep["msg"] = [hex(m) for m in msg_ids]
    rep["level_va"] = f"0x{MAIN_LEVEL_VA:X}"
    return rep


# v6-c: stock IQ menu tables, unreferenced once install() repointed the IQ node (no literal / movw-movt
# refs, checked 2026-12-15); exact bounds: 18 rows + NA terminator / 18 rows + 0xFFFFFFFF row.
OLD_IQ_VAL, OLD_IQ_VAL_END = 0x00EB3D5C, 0x00EB3DF4      # next table starts at 0xEB3DF4
OLD_IQ_DISP, OLD_IQ_DISP_END = 0x00EE6ED8, 0x00EE7268


# v6-j: stock film-sim menu tables (3 menus), unreferenced once insert_menu_items() repointed them.
# val = 9 rows + NA terminator (80 B), disp = 9 rows + 0xFFFFFFFF row (480 B).
OLD_FILM_MENU = {"old_menuA_val": (0x00E8F9F0, 80), "old_menuA_disp": (0x00E8E900, 480),
                 "old_menuB_val": (0x00EACC0C, 80), "old_menuB_disp": (0x00EB8B20, 480),
                 "old_menuC_val": (0x00EB41A0, 80), "old_menuC_disp": (0x00EA9DD0, 480)}


def reclaim_tables(img: Image, tables: dict) -> dict:
    """Zero unreferenced stock val/disp tables and return them as allocators (section-5 data caves)."""
    import numpy as np
    n = len(img.data) // 4 * 4
    w = np.frombuffer(bytes(img.data[:n]), dtype="<u4")
    out = {}
    for name, (lo, size) in tables.items():
        hi = lo + size
        term = img.u32(hi - 8) == NA if name.endswith("_val") else img.u32(hi - 48) == 0xFFFFFFFF
        if not term:
            raise SystemExit(f"{name} 0x{lo:X}: terminator not where expected")
        if np.count_nonzero((w >= lo) & (w < hi)):
            raise SystemExit(f"{name} 0x{lo:X}: still referenced")
        img.patch_bytes(lo, None, bytes(size), f"old stock table zeroed (reused as cave {name})")
        fw.CAVES[name] = (lo, hi)
        out[name] = Allocator(img, name)
    return out


def reclaim_old_iq(img: Image) -> dict:
    """Zero the stock IQ val/disp tables and return them as data allocators (old_iq_val, old_iq_disp)."""
    import numpy as np
    if img.u32(IQ_MENU + 0x10) == OLD_IQ_VAL or img.u32(IQ_MENU + 0x14) == OLD_IQ_DISP:
        raise SystemExit("IQ menu still uses its stock tables")
    if img.u32(OLD_IQ_VAL_END - 8) != NA or img.u32(OLD_IQ_DISP_END - 48) != 0xFFFFFFFF:
        raise SystemExit("old IQ tables not as mapped")
    out = {}
    for name, lo, hi in (("old_iq_val", OLD_IQ_VAL, OLD_IQ_VAL_END), ("old_iq_disp", OLD_IQ_DISP, OLD_IQ_DISP_END)):
        img.patch_bytes(lo, None, bytes(hi - lo), f"old stock IQ menu table zeroed (reused as cave {name})")
        fw.CAVES[name] = (lo, hi)
        out[name] = Allocator(img, name)
    n = len(img.data) // 4 * 4
    w = np.frombuffer(bytes(img.data[:n]), dtype="<u4")
    for lo, hi in ((OLD_IQ_VAL, OLD_IQ_VAL_END), (OLD_IQ_DISP, OLD_IQ_DISP_END)):
        if np.count_nonzero((w >= lo) & (w < hi)):
            raise SystemExit(f"old IQ table 0x{lo:X}: still referenced")
    return out
