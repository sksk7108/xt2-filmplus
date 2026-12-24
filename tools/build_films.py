"""Film set for X-T2 4.41: real menu names/descriptions; v3 also real icons.

  CLASSIC Neg.    mode 19  UI 2  CC base   (CN3 slot 2)   icons: v1/v2 borrowed CC, v3 own "N/C"
  NC Warm         mode 20  UI 6  PNS base  (CN3 slot 1)   icons: v1/v2 borrowed PNS, v3 own "N/W"  (layouts v1..fxb2)
  NOSTALGIC Neg.  mode 20  UI 6  PNS base, X-H1 NN curves/matrix, own "N/N" icons            (fxb3 replaces NC Warm)

Both sit right after CLASSIC CHROME in: still menu + C1-C7 (3 list groups), Q menu grid,
film-sim bracket 1/2/3.  Edit FILMS / FILMS_V6 below to rename (max 27 chars per text).

    python build_films.py                   -> build/films_v6_fxb3   (release v6-i: films + FX Blue menu + Fn key)
    python build_films.py --no-root-hook    -> build/films_v6_fxb3_nohook  (diagnostic: no 0xBF6014 hook)
    python build_films.py --no-fn           -> build/films_v6_fxb3_nofn    (no FX Blue on the Fn buttons)
    python build_films.py --layout v1       -> build/films_v1
    python build_films.py --layout caves    -> build/films_v2_caves   (cave test card, camera-proven)
    python build_films.py --layout icons    -> build/films_v3_icons   (option B: own icons + playback, camera-proven)
    python build_films.py --layout fxb1     -> build/films_v4_fxb1    (v3 + FX Blue fixed STRONG, test card FB-1, camera-proven)
    python build_films.py --layout fxb2     -> build/films_v5_fxb2    (v3 + FX Blue setting in IQ + C1-C7 menus, FB-2)

v3 (icons): NC Warm writes EXIF FilmMode 0x500 (PRO Neg. Std) so playback shows the PNS icon;
CLASSIC Neg. keeps 0x800 and gets a new playback element (index 0xD, film_playback.py).
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

import film_icons_xt2 as fi
import film_playback as fp
import film_stubs as fs
import fx_blue as fxb
import fxb_menu as fxm
import resources as rs
from film_menu import (BKT_DESCRIPTORS, NA, QGRID_DESCRIPTORS, add_cap_modes, bkt_conv_row, conv_row,
                       insert_group, insert_menu_items, set_bkt_conv_row, set_conv_row)
from fwimage import WORK, Allocator, Image, MultiAlloc

# NC/NN tone curves + matrices come from X-H1 Ultimate (github.com/cescqh-cloud/xh1_ultimate, commit 4d35a1c).
# That repo has no licence file, so the config is not redistributed here: download it into inputs/.
XH1_CFG = WORK / "inputs" / "xh1_ultimate_config.json"
XH1_CFG_SHA256 = "817f87feef70558a68da9bdfeed03ca4e84066b60757da93225e8b3fab7a652a"
AFTER_UI = 14
DISP_NAME, DISP_DESC = 2, 3   # disp row words: [2] name msg id, [3] description msg id
DISP_ICON_BIG, DISP_ICON_SMALL, DISP_ICON_6 = 1, 4, 6

FILMS = [
    dict(key="NC", name="CLASSIC Neg.", desc="Nostalgic hi-contrast neg.", bkt="CLASSIC Neg.", icon="NC",
         ui=2, bkup=2, ptp=0x10, preset=8, calib_b=0xF00A, exif=0x800, cap_from=13, disp_from=14),
    dict(key="NCW", name="NC Warm", desc="Warm tones, rich deep blues", bkt="NC Warm", icon="NW",
         ui=6, bkup=6, ptp=0x11, preset=1, calib_b=0xF006, exif=0x800, exif_v3=0x500, cap_from=11, disp_from=12),
]

# v6 (fxb3): NC Warm replaced by NOSTALGIC Neg. (same UI/mode/PNS base/caves, X-H1 NN curves+matrix,
# own "N/N" icons); film names stay English, descriptions Chinese (MSG_EXT, CJK = Unicode).
FILMS_V6 = [
    dict(FILMS[0], desc="高反差的怀旧负片色调"),
    dict(FILMS[1], key="NN", src="NN", name="NOSTALGIC Neg.", desc="琥珀色高光的怀旧负片风格",
         bkt="NOSTALGIC Neg.", icon="NN", exif=0xA00, exif_v3=0xA00),   # playback index 0xE (A)
]

# v3 icon placement: one cave per icon (two in s7_mid) so a bad cave = one broken icon on camera.
# Sizes: "C" icons ~2.5 KB, "W" icons ~1.9-2.0 KB. Proven caves: s6_head s6_text s6_ro;
# unproven: s7_mid s7_text s7_data. s6_ro also needs 1008 B for the bracket tables.
ICON_PLACE = {
    ("NC", "pb36"): "s6_head",       # menu rows [4]/[6] + playback (small layouts)
    ("NC", "q"): "s6_text",
    ("NC", "menu_big"): "s7_data",
    ("NC", "pb60"): "s7_text",       # playback (big layouts 0x26FBBB0 / 0x2700ACC)
    ("NCW", "pb36"): "s7_mid",
    ("NCW", "q"): "s7_mid",
    ("NCW", "menu_big"): "s6_ro",
    ("NN", "pb36"): "s7_mid",       # v6: NOSTALGIC Neg. takes NC Warm's caves
    ("NN", "q"): "s7_mid",
    ("NN", "menu_big"): "s6_ro",
    ("NN", "pb60"): "s6_ro",       # v6-c: real 60x30 icon for the big layouts (s6_ro bracket tables moved out)
}
OUT = {"v1": ("films_v1", "films-v1"), "caves": ("films_v2_caves", "films-v2-caves"),
       "icons": ("films_v3_icons", "films-v3-icons"),
       "fxb1": ("films_v4_fxb1", "films-v4-fxb1"),     # v3 + FX Blue fixed STRONG (imaging test card)
       "fxb2": ("films_v5_fxb2", "films-v5-fxb2"),    # v3 + FX Blue menu item OFF/WEAK/STRONG (NVRAM, C1-C7)
       "fxb3": ("films_v6_fxb3", "films-v6-fxb3")}    # fxb2 + submenu cursor fix + Chinese texts + Nostalgic Neg.


def main() -> int:
    global ICONS
    ICONS = LAYOUT in ("icons", "fxb1", "fxb2", "fxb3")
    if not XH1_CFG.is_file():
        raise SystemExit(f"missing {XH1_CFG}: download xh1_ultimate_config.json from X-H1 Ultimate (see README)")
    raw_cfg = XH1_CFG.read_bytes()
    if hashlib.sha256(raw_cfg).hexdigest() != XH1_CFG_SHA256:
        print(f"WARNING: {XH1_CFG.name} SHA-256 differs from the tested one; the output will not match the release SHA")
    xcfg = json.loads(raw_cfg.decode("utf-8"))["films"]
    films = []
    for i, s in enumerate(FILMS_V6 if LAYOUT == "fxb3" else FILMS):
        src = xcfg[s.get("src", "NC")]
        f = dict(s, slot=i + 1, mode=fs.FIRST_MODE + i, curves_rgb=src["curves_rgb"], matrix_q10=src["matrix_q10"])
        f["dev"] = f["mode"] + fs.DEV_OF_MODE
        if ICONS:
            f["exif"] = f.get("exif_v3", f["exif"])
        films.append(f)

    img = Image.load_stock()
    for f in films:
        assert conv_row(img, f["ui"]) == [f["ui"], NA, f["ui"], NA]
        assert bkt_conv_row(img, f["ui"]) == [f["ui"], NA, f["ui"], NA]
    data = Allocator(img, "s6_tail")
    if LAYOUT != "v1":
        # cave test card: each new cave carries one camera-visible feature
        code = Allocator(img, "s6_head")    # imaging stubs + curves/matrices  (exec)
        text = Allocator(img, "s5_tail")    # MSG_EXT + Q-grid tables          (data)
        bkt = Allocator(img, "s6_ro")       # 3 bracket menu tables            (data)
        qgrid = text
        pools = {"s6_tail": data, "s6_head": code, "s5_tail": text, "s6_ro": bkt}
        if ICONS:
            for n in ("s6_text", "s7_mid", "s7_text", "s7_data"):
                pools[n] = Allocator(img, n)
            if LAYOUT in ("fxb2", "fxb3"):
                pools["s5_text"] = Allocator(img, "s5_text")
    else:
        code = Allocator(img, "s6_text")
        text = code
        bkt = qgrid = MultiAlloc(data, code)
        pools = {"s6_tail": data, "s6_text": code}

    # bracket names copy the props of the bracket name of the film whose rows we borrow
    bkt_src = {14: 0x797, 12: 0x799}
    texts = []
    for f in films:
        bprops = struct.unpack_from("<5H", img.data, rs.MSG_PROPS + bkt_src[f["disp_from"]] * 10)
        texts += [(f["name"], rs.PROPS_NAME), (f["desc"], rs.PROPS_DESC), (f["bkt"], bprops)]
    if LAYOUT in ("fxb2", "fxb3"):
        fxm.load_props(img)
        texts += fxm.texts()
    ids = rs.add_msg_ext(img, text, texts)
    for i, f in enumerate(films):
        f["msg_name"], f["msg_desc"], f["msg_bkt"] = ids[3 * i: 3 * i + 3]

    for f in films:
        set_conv_row(img, f["ui"], (f["bkup"], f["ptp"], f["mode"], f["dev"]), f"UI {f['ui']} -> {f['key']}")
        set_bkt_conv_row(img, f["ui"], (f["bkup"], NA, f["mode"], f["dev"]), f"UI {f['ui']} -> {f['key']}")
    stubs = fs.install(img, code, films)     # first in `code` (v2 addresses unchanged)

    icon_rep = pb_rep = None
    menu_ov = {f["key"]: {DISP_NAME: f["msg_name"], DISP_DESC: f["msg_desc"]} for f in films}
    bkt_ov = {f["key"]: {2: f["msg_bkt"]} for f in films}
    q_ov = {f["key"]: {} for f in films}
    if ICONS:
        jobs = []
        for f in films:
            kinds = ["pb36", "q", "menu_big"] + (["pb60"] if f["exif"] in (0x800, 0xA00) else [])
            g = fi.make_icons(bytes(img.data), f["icon"][0], f["icon"][1])
            jobs += [(f"{f['key']}.{k}", g[k], pools[ICON_PLACE[(f["key"], k)]]) for k in kinds]
        icon_rep = fi.install(img, text, jobs)
        iid = icon_rep["ids"]
        for f in films:
            k = f["key"]
            menu_ov[k].update({DISP_ICON_BIG: iid[f"{k}.menu_big"], DISP_ICON_SMALL: iid[f"{k}.pb36"],
                               DISP_ICON_6: iid[f"{k}.pb36"]})
            bkt_ov[k][1] = iid[f"{k}.menu_big"]
            q_ov[k][0] = iid[f"{k}.q"]
        pb = [f for f in films if f["exif"] == 0x800]
        assert len(pb) == 1, "playback stub handles one new FilmMode (0x800)"
        pb_rep = fp.install(img, code, data, {"pb36": iid[f"{pb[0]['key']}.pb36"], "pb60": iid[f"{pb[0]['key']}.pb60"]})
        pb2 = [f for f in films if f["exif"] == 0xA00]
        if pb2:   # v6: NOSTALGIC Neg.; code in s7_mid (section-7 code segment); v6-c: own pb60 icon
            k2 = pb2[0]["key"]
            pb_rep["second"] = fp.install_second(img, pools["s7_mid"], data, pb_rep,
                                                 {"pb36": iid[f"{k2}.pb36"], "pb60": iid[f"{k2}.pb60"]})
    fxb_rep = None
    if LAYOUT == "fxb1":
        fxb_rep = fxb.install(img, pools["s6_text"], pools["s6_text"], stubs, len(films), ("const", 2))
    elif LAYOUT in ("fxb2", "fxb3"):
        fxb_rep = fxb.install(img, pools["s6_text"], pools["s6_tail"], stubs, len(films), ("mem", fxm.MAIN_LEVEL_VA))

    if LAYOUT == "fxb3":
        # v6-j: the 4 CapTables are read by section-5 boot code (via CapTableIndex) -> section 5, in the
        # stock film-menu tables freed by insert_menu_items (flash cold boot: s6/s7 not loaded yet).
        menus = insert_menu_items(img, data, AFTER_UI, [(f["ui"], f["disp_from"], menu_ov[f["key"]]) for f in films])
        pools["s5_pad0"] = Allocator(img, "s5_pad0")
        pools.update(fxm.reclaim_tables(img, fxm.OLD_FILM_MENU))
        cap_alloc = MultiAlloc(*(pools[f"old_menu{x}_disp"] for x in "ABC"))
        caps = add_cap_modes(img, cap_alloc, [(f["mode"], f["cap_from"]) for f in films])
        # code_boot / data / IQ tables: section 5. code_ui: UI value JT lives in s6 (UI time only).
        fxm_caves = dict(code_boot="s5_text", code_ui="s6_head", data="s5_pad0", iq_small="s5_text",
                         iq_val="s5_text", iq_disp="s5_text", c17_val="s6_tail", c17_disp="s7_text",
                         c17_small="s7_data")
    else:
        caps = add_cap_modes(img, data, [(f["mode"], f["cap_from"]) for f in films])
        menus = insert_menu_items(img, data, AFTER_UI, [(f["ui"], f["disp_from"], menu_ov[f["key"]]) for f in films])
        fxm_caves = dict(code_boot="s6_head", code_ui="s6_head", data="s6_tail", iq_small="s5_text",
                         iq_val="s5_text", iq_disp="s5_text", c17_val="s6_tail", c17_disp="s7_text",
                         c17_small="s7_data")
    fxm_rep = None
    if LAYOUT == "fxb3":
        # v6-c: FX Blue menu first (repoints the IQ node), then the freed stock IQ tables take the
        # bracket tables, so s6_ro keeps one contiguous block for the NN 60x30 playback icon.
        fxm_rep = fxm.install(img, ids[-len(fxm.texts()):], pools, fxm_caves)
        pools.update(fxm.reclaim_old_iq(img))
        bkt = MultiAlloc(pools["old_iq_val"], pools["old_iq_disp"])
    shared: dict = {}
    menus += insert_group(img, bkt, BKT_DESCRIPTORS, AFTER_UI,
                          [(f["ui"], f["disp_from"], bkt_ov[f["key"]]) for f in films], "bracket", shared)
    if LAYOUT != "v1":
        shared = {}   # keep Q-grid entirely in its own cave (no val reuse from s6_ro)
    menus += insert_group(img, qgrid, QGRID_DESCRIPTORS, AFTER_UI,
                          [(f["ui"], f["disp_from"], q_ov[f["key"]]) for f in films], "Q-grid", shared)
    if LAYOUT == "fxb2":   # after add_cap_modes: the CapTableIndex copy must carry the patched film slots
        fxm_rep = fxm.install(img, ids[-len(fxm.texts()):], pools, fxm_caves)

    fnx_rep = None
    if LAYOUT == "fxb3":
        # v6-f: shooting/info film icon, 8 UI-value chains (5 portrait/info + 3 landscape), icon-swap on the
        # stock CC element -> no writable data needed (v6-e's element copies in RO caves froze on rotation)
        lv_code = [pools[n] for n in ("s7_mid", "s7_text", "s6_text", "s6_head") if n in pools]
        pb_rep["lv"] = fp.install_lv_swap(img, lv_code, [(f["ui"], iid[f"{f['key']}.pb36"]) for f in films])
        # v6-g: FX Blue on the Fn buttons (replaces PLAYBACK; opens the grain-style popup with an FX Blue root)
        import fn_fxblue
    if LAYOUT == "fxb3" and not NO_FN:
        fm_ids = ids[-len(fxm.texts()):]          # title, STRONG, WEAK, OFF, (empty help)
        fn_code = MultiAlloc(*(pools[n] for n in ("s7_text", "s7_mid")))
        # v6-i: the root getter 0xBF6014 is section-5 code; section 5 never branches into 6/7 (stock: 1 / 6 of
        # ~133k branches) -> hook in s5_text and the FX Blue popup tables in section-5 data.
        # (v6-g hook in s7, v6-h hook in s6: both black screen at boot.)
        fn_data = MultiAlloc(*(pools[n] for n in ("s5_tail", "s5_pad0", "old_menuC_val", "old_menuB_val")))
        fnx_rep = fn_fxblue.install(img, pools["s5_text"], fn_code, fn_data, fm_ids[0], tuple(fm_ids[1:4]),
                                    root_hook=ROOT_HOOK)

    out_name, build_name = OUT[LAYOUT]
    if LAYOUT == "fxb3" and NO_FN:
        out_name += "_nofn"     # never overwrite the release build
    elif LAYOUT == "fxb3" and not ROOT_HOOK:
        out_name += "_nohook"
    out = WORK / "build" / out_name
    keep = ("key", "name", "desc", "slot", "ui", "bkup", "ptp", "mode", "dev", "preset", "calib_b", "exif",
            "msg_name", "msg_desc", "msg_bkt", "disp_from", "bkt")
    notes = {"films": [{k: f[k] for k in keep} for f in films], "caps": caps, "menus": menus, "stubs": stubs,
             "msg_ext_ids": [hex(i) for i in ids],
             "layout": LAYOUT,
             "cave_use": {k: [a.used(), a.free()] for k, a in pools.items()}}
    if icon_rep:
        notes["icons"] = icon_rep
        notes["playback"] = pb_rep
    if fxb_rep:
        notes["fx_blue"] = fxb_rep
    if fxm_rep:
        notes["fx_blue_menu"] = fxm_rep
    if fnx_rep:
        notes["fx_blue_fn"] = fnx_rep
    digest = img.save(out, build_name, notes)
    print(" | ".join(f"{k} used {a.used()} free {a.free()}" for k, a in pools.items()))
    print(f"msg ids: {[hex(i) for i in ids]}  menu order: {menus[0]['order']}")
    if icon_rep:
        for r in icon_rep["icons"]:
            print(f"  icon {r['name']:<13} {r['id']}  @{r['va']} ({r['len']} B, {r['cave']})")
        print(f"  ICO_EXT -> {icon_rep['table']}  limit {icon_rep['limit']}  | playback conv {pb_rep['conv']}")
        for h in pb_rep["hooks"]:
            print(f"  hook {h['site']} -> stub {h['stub']} desc {h['desc']} (from {h['from']}) icon {h['icon']}")
    if fxb_rep:
        print(f"  FX Blue stub {fxb_rep['stub']} ({fxb_rep['len']} B) deltas {fxb_rep['deltas']} level {fxb_rep['level_src']}")
    if fxm_rep:
        print(f"  FX Blue item {fxm_rep['item']}: read {fxm_rep['read']} write {fxm_rep['write']} copy {fxm_rep['copy']}"
              f" capidx {fxm_rep['capidx']} msg {fxm_rep['msg']}")
        for k, m in fxm_rep["menus"].items():
            print(f"    {k}: {m}")
    if fnx_rep:
        print(f"  FX Blue Fn: {fnx_rep}")
    print(f"changes: {len(img.changes)}")
    print(f"{out}\\ffboot.bin sha256={digest}")
    return 0


LAYOUT = "v1"
ICONS = False
ROOT_HOOK = True
NO_FN = False

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout", choices=list(OUT), default="fxb3",
                    help="fxb3 = the released v6-i build; the others are older test layouts kept for reference")
    ap.add_argument("--xh1-config", type=Path, default=XH1_CFG, help="X-H1 Ultimate xh1_ultimate_config.json")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--no-root-hook", action="store_true",
                   help="fxb3 diagnostic build: skip the 0xBF6014 hook (Fn FX Blue opens the grain popup); "
                        "output goes to build/films_v6_fxb3_nohook")
    g.add_argument("--no-fn", action="store_true",
                   help="fxb3 without FX Blue on the Fn buttons (films + FX Blue menu only); "
                        "output goes to build/films_v6_fxb3_nofn")
    a = ap.parse_args()
    LAYOUT, XH1_CFG, ROOT_HOOK, NO_FN = a.layout, a.xh1_config, not a.no_root_hook, a.no_fn
    sys.exit(main())
