"""film_playback.py — playback / info-display film icon for a new FilmMode (X-T2 4.41).

Chain (notes/playback_film_display.md):
  0x2A6A54C  FilmMode (r1) -> playback index byte [r0+0x39F]   (0..0xC, else 0xFF)
  -> setter 0x2A5ED0C -> *(0x24318B8)+0x42B -> predicate 0x24F0DFC(k) == (value == k)
  -> 6 layout functions: if/else chain `pred(k) ? show(desc_k)`; last link = BWB (k=11).

Patch:
  * conversion: the final `b 0x2A6A610` (B&W fallback) at 0x2A6A5E8 -> stub:
        cmp r1,#0x800 ; bne 0x2A6A610 ; mov r3,#0xD ; strb r3,[r0,#0x39F] ; b 0x2A6A668
    (same mapping X-H1 2.15 has natively: 0x700 -> 0xD in 0x2E6AEEC). 0xD is only ever
    compared by the predicate; no table is indexed by it (checked 2026-12-14: all 0x42B /
    0x39F code refs are setting-id dispatch, 0x24F0E9C returns availability, not the value).
  * each layout function: the last chain `bne end` (skip BWB) -> stub:
        mov r0,#0xD ; bl pred ; uxtb r0,r0 ; cmp r0,#1 ; bne end ; ldr r0,=desc ; bl show ; b end
    r0-r3 are dead at `end` (both stock paths reach it with or without a bl).
  * desc = copy of that function's CLASSIC CHROME element (0x54 B), word[1] = new icon id.
"""
from __future__ import annotations

import struct

from fwimage import Image, branch

CONV_SITE, CONV_STOCK = 0x02A6A5E8, 0xEA000008       # b 0x2A6A610
CONV_BW, CONV_END = 0x02A6A610, 0x02A6A668
PB_INDEX = 0xD
PRED = 0x024F0DFC
SHOW = 0x024B9FFC
FILM_GET = 0x024EC730    # u64 setting getter; 0x1FC = film-sim UI value
DESC_LEN = 0x54
CC_ICON = {"pb36": 0xFF0002CB, "pb60": 0xFF0004F1}

# (final `bne end` site, end label, CC element descriptor, icon kind)
HOOKS = [
    (0x026EBD3C, 0x026EBD48, 0x029AB938, "pb36"),
    (0x026EF57C, 0x026EF588, 0x029B0F84, "pb36"),
    (0x026F2FE8, 0x026F2FF4, 0x029B6F00, "pb36"),
    (0x026F67F4, 0x026F6800, 0x029BC5F4, "pb36"),
    (0x026FFBBC, 0x026FFBC8, 0x029CACA0, "pb60"),
    (0x02704AD8, 0x02704AE4, 0x029D250C, "pb60"),
]


def _w(*ws: int) -> bytes:
    return struct.pack(f"<{len(ws)}I", *ws)


def install(img: Image, code, data, icons: dict[str, int], film_mode: int = 0x800) -> dict:
    """icons = {"pb36": id, "pb60": id}. code: executable cave (stubs); data: element descriptors
    (byte-identical copies are stored once)."""
    descs: dict[bytes, int] = {}
    if film_mode != 0x800:
        raise SystemExit("conversion stub only encodes cmp r1,#0x800")
    rep = {"conv": None, "hooks": []}
    # ---- conversion stub
    if img.u32(CONV_SITE) != CONV_STOCK:
        raise SystemExit("conversion site not stock")
    va = code.alloc(bytes(20), "playback conv stub (placeholder)", align=4)
    blob = _w(0xE3510B02,                                   # cmp r1, #0x800
              branch(va + 4, CONV_BW, cond=0x1),            # bne B&W fallback
              0xE3A03000 | PB_INDEX,                        # mov r3, #0xD
              0xE5C0339F,                                   # strb r3, [r0, #0x39f]
              branch(va + 16, CONV_END))                    # b epilogue
    img.data[va:va + 20] = blob
    img.changes[-1]["new"] = blob.hex()
    img.changes[-1]["why"] = img.changes[-1]["why"].replace("(placeholder)", "0x800 -> 0xD")
    img.patch_u32(CONV_SITE, CONV_STOCK, branch(CONV_SITE, va), "playback conv: B&W fallback -> 0x800 stub")
    rep["conv"] = f"0x{va:X}"
    # ---- element descriptors + per-function stubs
    for site, end, cc, kind in HOOKS:
        if img.u32(site) != branch(site, end, cond=0x1):
            raise SystemExit(f"hook 0x{site:X}: not `bne 0x{end:X}`")
        d = bytearray(img.bytes_at(cc, DESC_LEN))
        if struct.unpack_from("<I", d, 4)[0] != CC_ICON[kind]:
            raise SystemExit(f"desc 0x{cc:X}: not the CC element")
        struct.pack_into("<I", d, 4, icons[kind])
        if bytes(d) not in descs:
            descs[bytes(d)] = data.alloc(bytes(d), f"playback element (copy of CC 0x{cc:X}) icon {icons[kind]:#x}", align=4)
        dva = descs[bytes(d)]
        sva = code.alloc(bytes(36), "playback hook stub (placeholder)", align=4)
        blob = _w(0xE3A00000 | PB_INDEX,                    # mov r0, #0xD
                  branch(sva + 4, PRED, link=True),         # bl pred
                  0xE6EF0070,                               # uxtb r0, r0
                  0xE3500001,                               # cmp r0, #1
                  branch(sva + 16, end, cond=0x1),          # bne end
                  0xE59F0004,                               # ldr r0, [pc, #4]  (-> sva+32)
                  branch(sva + 24, SHOW, link=True),        # bl show
                  branch(sva + 28, end),                    # b end
                  dva)                                      # .word desc
        img.data[sva:sva + 36] = blob
        img.changes[-1]["new"] = blob.hex()
        img.changes[-1]["why"] = img.changes[-1]["why"].replace("(placeholder)", f"for 0x{site:X}")
        img.patch_u32(site, branch(site, end, cond=0x1), branch(site, sva, cond=0x1),
                      f"layout chain: last bne -> film 0xD stub")
        rep["hooks"].append({"site": f"0x{site:X}", "end": f"0x{end:X}", "stub": f"0x{sva:X}",
                             "desc": f"0x{dva:X}", "from": f"0x{cc:X}", "icon": f"{icons[kind]:#x}"})
    return rep


# ---------------------------------------------------------------------------------------------
# Live-view (shooting) film icon, 2026-12-15 (v6-d). Not the playback chain: 0x2723F18(x, y) reads
# the film-sim UI value r4:r5 = 0x24EC730(0x1FC) and flag r3 = (0x24FD534() == 0), then an if-chain
# on the UI value (3,1,0xE,0xD,0xC,8,0xA,9,0xB,5,0x10,0x12,0x11,0x13) -> element 0x2A1B238 + k*0x54
# (36x36 icons 0x2C9..0x2D6; CC = UI 0xE = element 2 @0x2A1B2E0, icon 0x2CB); each case stores x/y
# into the element (+0x14/+0x16) and calls show 0x24B9FFC. New films (UI 2 / 6) match no case.
# Patch: the last case's first insn `cmp r5,#0` @0x2724238 -> b stub (UI 2/6 -> own element copy).
LV_SITE, LV_SITE_INSN, LV_BACK = 0x02724238, 0xE3550000, 0x0272423C
LV_CC_ELEM, LV_CC_ICON = 0x02A1B2E0, 0xFF0002CB


def install_lv(img: Image, code, data, films: list[tuple[int, int]]) -> dict:
    """films = [(ui_value, icon_id), ...] (max 2). code: executable cave; data: writable (x/y are stored)."""
    from film_stubs import _a
    if img.u32(LV_SITE) != LV_SITE_INSN or img.u32(LV_CC_ELEM + 4) != LV_CC_ICON:
        raise SystemExit("LV film icon site not as mapped")
    if not 1 <= len(films) <= 2:
        raise SystemExit("LV stub handles 1..2 films")
    descs = []
    for ui, icon in films:
        d = bytearray(img.bytes_at(LV_CC_ELEM, DESC_LEN))
        struct.pack_into("<I", d, 4, icon)
        descs.append(data.alloc(bytes(d), f"LV film element UI {ui} (copy of CC 0x{LV_CC_ELEM:X}) icon {icon:#x}", align=4))
    cases = "\n".join(f"        cmp    r4, #{ui:#x}\n        beq    f{i}" for i, (ui, _) in enumerate(films))
    loads = "\n".join(f"""    f{i}:
        movw   r0, #{d & 0xFFFF:#x}
        movt   r0, #{d >> 16:#x}
        b      show_it""" for i, d in enumerate(descs))

    def build(va: int) -> bytes:
        return _a(f"""
        cmp    r5, #0
        bne    {LV_BACK:#x}
{cases}
        cmp    r5, #0
        b      {LV_BACK:#x}
{loads}
    show_it:
        tst    r3, #1
        beq    fail
        strh   r7, [r0, #0x14]
        strh   r6, [r0, #0x16]
        bl     {SHOW:#x}
        pop    {{r4, r5, r6, r7, fp, pc}}
    fail:
        cmp    r5, #0
        b      {LV_BACK:#x}
        """, va)

    va = (code.cur + 15) & ~15
    got = code.alloc(build(va), "LV film icon stub (UI " + "/".join(str(u) for u, _ in films) + ")")
    assert got == va
    img.patch_u32(LV_SITE, LV_SITE_INSN, branch(LV_SITE, va), "LV film icon chain: last case -> new-film stub")
    return {"site": f"0x{LV_SITE:X}", "stub": f"0x{va:X}",
            "elems": [{"ui": ui, "desc": f"0x{d:X}", "icon": f"{ic:#x}"} for (ui, ic), d in zip(films, descs)]}


# v6-e: the shooting/info film icon has 5 identical if-chains on the film-sim UI value (r4:r5), not one.
# Each spec: site = `cmp r5,#0` of the last case (0x13), followed by `cmpeq r4,#0x13`; the case after
# show either pops (small fns) or falls into `end`. flag = availability reg (r3 / sl), x/y = regs stored
# at elem +0x14/+0x16, ralign = 0x2675D3C also stores pos.x = -(w)-2 (from area word +0x18) at +0x10.
LV_CHAINS = [
    dict(name="0x2723F18", site=0x02724238, end=None, cc=0x02A1B2E0, flag="r3", x="r7", y="r6", ralign=False),
    dict(name="0x2723BB8", site=0x02723ED8, end=None, cc=0x02A1516C + 2 * 0x54, flag="r3", x="r7", y="r6", ralign=False),
    dict(name="0x2673F24", site=0x02674600, end=0x0267463C, cc=0x02931B2C + 0x3F0 + 2 * 0x54, flag="sl", x="r6", y="r7",
         ralign=False),
    dict(name="0x26748E8", site=0x02674FC4, end=0x02675000, cc=0x029326A8 + 0x3F0 + 2 * 0x54, flag="sl", x="r6", y="r7",
         ralign=False),
    dict(name="0x2675D3C", site=0x02676708, end=0x02676764, cc=0x02933E9C + 0x3F0 + 2 * 0x54, flag="sl", x="r6", y="r7",
         ralign=True),
]
POP_R4_R7_FP_PC_EQ = 0x08BD88F0


class FirstFit:
    """Place each blob in the first allocator that still has room."""

    def __init__(self, allocs):
        self.allocs = list(allocs)

    def alloc(self, blob: bytes, why: str, align: int = 4) -> int:
        for a in self.allocs:
            if ((a.cur + align - 1) & ~(align - 1)) + len(blob) <= a.end:
                return a.alloc(blob, why, align=align)
        raise SystemExit(f"no cave has room for {len(blob)} B ({why}); free: "
                         + ", ".join(f"0x{a.start:X}:{a.end - a.cur}" for a in self.allocs))


def install_lv_all(img: Image, code, data_allocs, films: list[tuple[int, int]]) -> dict:
    """films = [(ui_value, icon_id), ...] (1..2). code: executable cave; data_allocs: writable caves."""
    from film_stubs import _a
    data = FirstFit(data_allocs)
    if not 1 <= len(films) <= 2:
        raise SystemExit("LV stub handles 1..2 films")
    rep = {"chains": []}
    descs: dict[bytes, int] = {}
    for c in LV_CHAINS:
        site = c["site"]
        if img.u32(site) != 0xE3550000 or img.u32(site + 4) != 0x03540013:
            raise SystemExit(f"LV chain {c['name']}: last case not `cmp r5,#0 ; cmpeq r4,#0x13` at 0x{site:X}")
        tail = img.u32(site + 0x14)
        if c["end"] is None:
            if tail != POP_R4_R7_FP_PC_EQ:
                raise SystemExit(f"LV chain {c['name']}: no popeq after last case")
        elif tail != branch(site + 0x14, c["end"], cond=0x0):
            raise SystemExit(f"LV chain {c['name']}: last case not `beq 0x{c['end']:X}`")
        if img.u32(c["cc"] + 4) != LV_CC_ICON or img.u32(c["cc"] + 12) != 7:
            raise SystemExit(f"LV chain {c['name']}: 0x{c['cc']:X} is not the CC element")
        dv = []
        for ui, icon in films:
            d = bytearray(img.bytes_at(c["cc"], DESC_LEN))
            struct.pack_into("<I", d, 4, icon)
            if bytes(d) not in descs:
                descs[bytes(d)] = data.alloc(bytes(d), f"LV film element UI {ui} (copy of CC 0x{c['cc']:X}) icon {icon:#x}")
            dv.append(descs[bytes(d)])
        back = site + 4
        cases = "\n".join(f"        cmp    r4, #{ui:#x}\n        beq    f{i}" for i, (ui, _) in enumerate(films))
        loads = "\n".join(f"""    f{i}:
        movw   r0, #{d & 0xFFFF:#x}
        movt   r0, #{d >> 16:#x}
        b      go""" for i, d in enumerate(dv))
        ralign = """
        ldrh   r1, [r0, #0x18]
        mvn    r1, r1
        sub    r1, r1, #1
        strh   r1, [r0, #0x10]""" if c["ralign"] else ""
        ret = "pop    {r4, r5, r6, r7, fp, pc}" if c["end"] is None else f"b      {c['end']:#x}"

        def build(va: int) -> bytes:
            return _a(f"""
        cmp    r5, #0
        bne    {back:#x}
{cases}
    fail:
        cmp    r5, #0
        b      {back:#x}
{loads}
    go:
        tst    {c['flag']}, #1
        beq    fail{ralign}
        strh   {c['x']}, [r0, #0x14]
        strh   {c['y']}, [r0, #0x16]
        bl     {SHOW:#x}
        {ret}
            """, va)

        va = (code.cur + 3) & ~3
        got = code.alloc(build(va), f"LV film icon stub chain {c['name']}", align=4)
        assert got == va
        img.patch_u32(site, 0xE3550000, branch(site, va), f"LV film chain {c['name']}: last case -> new-film stub")
        rep["chains"].append({"fn": c["name"], "site": f"0x{site:X}", "stub": f"0x{va:X}",
                              "elems": [f"0x{d:X}" for d in dv]})
    return rep


# v6-f (2026-12-15): v6-e froze on rotation because its element copies sat in read-only caves
# (s6_ro / old_capidx / s5_tail) and every show stores x/y into the element. New approach: no copies.
# The stub borrows the stock CC element: icon word +4 := new icon, then runs a verbatim copy of the
# stock CC case body (x/y stores, right-align, bl show), restores +4 = 0xFF0002CB, and ends like the
# CC case (pop / b join). Also covers the 3 landscape chains that keep the film value on the stack
# (0x25ED270 / 0x25EDB0C [fp,#-0x4c], 0x26752AC [fp,#-0x6c]); there the site is the last case's ldrd.
LV_SWAP_CHAINS = [  # (function, last-case site)
    (0x02723F18, 0x02724238), (0x02723BB8, 0x02723ED8), (0x02673F24, 0x02674600),
    (0x026748E8, 0x02674FC4), (0x02675D3C, 0x02676708),
    (0x025ED270, 0x025ED91C), (0x025EDB0C, 0x025EE1B8), (0x026752AC, 0x02675988),
]


def _lv_chain_parse(img: Image, fn: int, site: int) -> dict:
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    ins = list(md.disasm(bytes(img.data[fn:site + 0x20]), fn))
    at = {i.address: i for i in ins}
    s0 = at[site]
    load = s0.mnemonic == "ldrd"
    k = 1 if load else 0
    cmp_hi, cmpeq, andeq = at[site + 4 * k], at[site + 4 * k + 4], at[site + 4 * k + 12]
    hi = cmp_hi.op_str.split(",")[0]
    lo = cmpeq.op_str.split(",")[0]
    if not (cmp_hi.mnemonic == "cmp" and cmp_hi.op_str.endswith("#0") and cmpeq.mnemonic == "cmpeq"
            and cmpeq.op_str.endswith("#0x13") and andeq.mnemonic == "andeq"):
        raise SystemExit(f"LV chain 0x{fn:X}: last case at 0x{site:X} not as mapped")
    flag = andeq.op_str.split(",")[1].strip()
    # CC case: `cmpeq rX, #0xe` -> next beq -> body up to the first unconditional b / pop
    cc_i = [n for n, i in enumerate(ins) if i.mnemonic == "cmpeq" and i.op_str.endswith("#0xe")]
    if len(cc_i) != 1:
        raise SystemExit(f"LV chain 0x{fn:X}: {len(cc_i)} CC compares")
    n = cc_i[0]
    while ins[n].mnemonic != "beq":
        n += 1
    body, term = [], None
    for i in ins[n + 1:]:
        if i.mnemonic in ("b", "pop"):
            term = i
            break
        if i.mnemonic.startswith("b") and i.mnemonic != "bl" or "pc" in i.op_str:
            raise SystemExit(f"LV chain 0x{fn:X}: CC body has {i.mnemonic} {i.op_str} at 0x{i.address:X}")
        body.append(i)
    txt = lambda i: f"{i.mnemonic} {i.op_str.lstrip('#')}" if i.mnemonic in ("b", "bl") else f"{i.mnemonic} {i.op_str}"
    # CC element = first movw/movt r0 pair + add r0 offsets in the body
    r0 = 0
    for i in body:
        if i.op_str.startswith("r0, #") and i.mnemonic in ("movw", "movt"):
            v = int(i.op_str.split("#")[1], 0)
            r0 = (r0 & 0xFFFF0000 | v) if i.mnemonic == "movw" else (r0 & 0xFFFF | v << 16)
        elif i.mnemonic == "add" and i.op_str.startswith("r0, r0, #"):
            r0 += int(i.op_str.split("#")[1], 0)
    if img.u32(r0 + 4) != LV_CC_ICON or img.u32(r0 + 12) != 7:
        raise SystemExit(f"LV chain 0x{fn:X}: derived CC element 0x{r0:X} is not CC")
    shows = [i.address for i in body if i.mnemonic == "bl" and i.op_str == f"#{SHOW:#x}"]
    if len(shows) != 1:
        raise SystemExit(f"LV chain 0x{fn:X}: CC body has {len(shows)} bl show")
    return dict(load=load, site_txt=txt(s0), lo=lo, hi=hi, flag=flag, cc=r0,
                body=[txt(i) for i in body], term=txt(term), cc_case=f"0x{ins[n].address + 4:X}", show_at=shows[0])


def install_lv_swap(img: Image, code_allocs, films: list[tuple[int, int]]) -> dict:
    """films = [(ui_value, icon_id), ...] (1..2). code_allocs: executable caves. No data needed.
    Per chain: last case -> small stub `film in films && flag ? b <stock CC case body> : <stock last case>`.
    Each CC body's `bl show` -> `bl show_film` (shared): re-reads the film value 0x24EC730(0x1FC); for a
    new film it swaps the element icon word +4, calls show, restores it; otherwise tail-calls show."""
    from film_stubs import _a
    code = FirstFit(code_allocs)
    if not 1 <= len(films) <= 2:
        raise SystemExit("LV stub handles 1..2 films")
    rep = {"chains": []}

    def place(build, why):
        size = len(build(0x02000000))
        va = code.alloc(bytes(size), why + " (placeholder)", align=4)
        blob = build(va)
        assert len(blob) == size
        img.data[va:va + size] = blob
        img.changes[-1]["new"] = blob.hex()
        img.changes[-1]["why"] = img.changes[-1]["why"].replace(" (placeholder)", "")
        return va

    sel = "\n".join(f"""        cmp    r0, #{ui:#x}
        movweq r5, #{ic & 0xFFFF:#x}
        movteq r5, #{ic >> 16:#x}
        beq    swap""" for ui, ic in films)
    wrap = place(lambda va: _a(f"""
        push   {{r4, r5, r6, lr}}
        mov    r4, r0
        mov    r0, #0x1fc
        bl     {FILM_GET:#x}
        cmp    r1, #0
        bne    plain
{sel}
    plain:
        mov    r0, r4
        pop    {{r4, r5, r6, lr}}
        b      {SHOW:#x}
    swap:
        ldr    r6, [r4, #4]
        str    r5, [r4, #4]
        mov    r0, r4
        bl     {SHOW:#x}
        str    r6, [r4, #4]
        pop    {{r4, r5, r6, pc}}
        """, va), "LV show_film wrapper (new-film icon swap)")
    rep["show_film"] = f"0x{wrap:X}"
    for fn, site in LV_SWAP_CHAINS:
        p = _lv_chain_parse(img, fn, site)
        lo, hi = p["lo"], p["hi"]
        ccase, show_at = int(p["cc_case"], 16), p["show_at"]
        cmps = f"        cmp    {lo}, #{films[0][0]:#x}" + "".join(f"\n        cmpne  {lo}, #{ui:#x}" for ui, _ in films[1:])
        stub = place(lambda va: _a(f"""
        {p['site_txt'] if p['load'] else ''}
        cmp    {hi}, #0
        bne    fail
{cmps}
        bne    fail
        tst    {p['flag']}, #1
        bne    {ccase:#x}
    fail:
        {p['site_txt']}
        b      {site + 4:#x}
        """, va), f"LV film chain stub 0x{fn:X}")
        img.patch_u32(site, img.u32(site), branch(site, stub), f"LV film chain 0x{fn:X}: last case -> new-film stub")
        img.patch_u32(show_at, branch(show_at, SHOW, link=True), branch(show_at, wrap, link=True),
                      f"LV film chain 0x{fn:X}: CC case bl show -> bl show_film")
        rep["chains"].append({"fn": f"0x{fn:X}", "site": f"0x{site:X}", "stub": f"0x{stub:X}", "cc": f"0x{p['cc']:X}",
                              "cc_case": p["cc_case"], "show_at": f"0x{show_at:X}", "flag": p["flag"],
                              "val": f"{lo}:{hi}"})
    return rep


PB_INDEX2 = 0xE


def install_second(img: Image, code, data, first: dict, icons: dict[str, int], film_mode: int = 0xA00) -> dict:
    """Second new FilmMode (v6: NOSTALGIC Neg. 0xA00 -> index 0xE), chained behind the first one:
      conv stub word 1 `bne B&W` -> `bne conv2`: cmp r1,#0xA00 ; bne B&W ; mov r3,#0xE ; strb ; b end
      each first-film hook stub word 4 `bne end` -> `bne s2`: same 9-word template with 0xE / desc2.
    icons: {"pb36": id, "pb60": id} (pb60 may equal pb36: big layouts borrow the 36 px icon)."""
    if film_mode != 0xA00:
        raise SystemExit("second conversion stub only encodes cmp r1,#0xA00")
    rep = {"conv": None, "hooks": []}
    cva = int(first["conv"], 16)
    va = code.alloc(bytes(20), "playback conv stub 2 (placeholder)", align=4)
    blob = _w(0xE3510C0A,                                   # cmp r1, #0xA00
              branch(va + 4, CONV_BW, cond=0x1),            # bne B&W fallback
              0xE3A03000 | PB_INDEX2,                       # mov r3, #0xE
              0xE5C0339F,                                   # strb r3, [r0, #0x39f]
              branch(va + 16, CONV_END))                    # b epilogue
    img.data[va:va + 20] = blob
    img.changes[-1]["new"] = blob.hex()
    img.changes[-1]["why"] = img.changes[-1]["why"].replace("(placeholder)", "0xA00 -> 0xE")
    img.patch_u32(cva + 4, branch(cva + 4, CONV_BW, cond=0x1), branch(cva + 4, va, cond=0x1),
                  "playback conv stub 1: not 0x800 -> try 0xA00")
    rep["conv"] = f"0x{va:X}"
    descs: dict[bytes, int] = {}
    for (site, end, cc, kind), h in zip(HOOKS, first["hooks"]):
        s1 = int(h["stub"], 16)
        if img.u32(s1 + 16) != branch(s1 + 16, end, cond=0x1):
            raise SystemExit(f"first stub 0x{s1:X}: word 4 is not `bne 0x{end:X}`")
        d = bytearray(img.bytes_at(cc, DESC_LEN))
        struct.pack_into("<I", d, 4, icons[kind])
        if bytes(d) not in descs:
            descs[bytes(d)] = data.alloc(bytes(d), f"playback element 2 (copy of CC 0x{cc:X}) icon {icons[kind]:#x}",
                                         align=4)
        dva = descs[bytes(d)]
        sva = code.alloc(bytes(36), "playback hook stub 2 (placeholder)", align=4)
        blob = _w(0xE3A00000 | PB_INDEX2,                   # mov r0, #0xE
                  branch(sva + 4, PRED, link=True),
                  0xE6EF0070,                               # uxtb r0, r0
                  0xE3500001,                               # cmp r0, #1
                  branch(sva + 16, end, cond=0x1),          # bne end
                  0xE59F0004,                               # ldr r0, [pc, #4]
                  branch(sva + 24, SHOW, link=True),
                  branch(sva + 28, end),
                  dva)
        img.data[sva:sva + 36] = blob
        img.changes[-1]["new"] = blob.hex()
        img.changes[-1]["why"] = img.changes[-1]["why"].replace("(placeholder)", f"for 0x{site:X}")
        img.patch_u32(s1 + 16, branch(s1 + 16, end, cond=0x1), branch(s1 + 16, sva, cond=0x1),
                      "film 0xD stub: not 0xD -> try 0xE")
        rep["hooks"].append({"site": f"0x{site:X}", "stub": f"0x{sva:X}", "desc": f"0x{dva:X}",
                             "icon": f"{icons[kind]:#x}"})
    return rep
