"""Film-simulation menu / ConvTable / CapTable plumbing for X-T2 4.41.

Facts (see notes/stock_tables_dump.txt):
  * Main ConvTable 0xE8BBB4: 16-byte rows {bkup, ptp, mode, dev}, row index == UI value.
  * Three val/disp menu table pairs, referenced by four descriptors (+0x14 val, +0x18 disp).
    val: 8-byte {ui, sub} items terminated by ui == 0x7FFFFFFE; disp: 48-byte items, one per val item.
  * CapTables: 12-byte {mode, 8 flag bytes}, terminated by mode == 0x7FFFFFFE; pointer slots below.
"""
from __future__ import annotations

import struct

from fwimage import Allocator, Image

NA = 0x7FFFFFFE
CONV_MAIN = 0xE8BBB4
CONV_ROWS = 20
MENU_DESCRIPTORS = {  # descriptor -> (val, disp) stock pointers
    0xEE5144: (0xE8F9F0, 0xE8E900),
    0xEEA330: (0xEACC0C, 0xEB8B20),
    0xEBCDF8: (0xEB41A0, 0xEA9DD0),
    0xEDB9F4: (0xEB41A0, 0xEA9DD0),
}
CAP_SLOTS = {"CapMain": 0xE7C5F8, "CapBkt1": 0xE7C888, "CapBkt2": 0xE7C890, "CapBkt3": 0xE7C898}

UI_NAMES = {0: "PROVIA", 1: "ASTIA", 2: "(F1c hidden)", 3: "VELVIA", 4: "B&W", 5: "SEPIA", 6: "(CHROME hidden)",
            12: "PRO Neg Std", 13: "PRO Neg Hi", 14: "CLASSIC CHROME", 15: "ACROS group", 7: "MONO group"}


def conv_row(img: Image, ui: int) -> list[int]:
    return img.words(CONV_MAIN + ui * 16, 4)


def set_conv_row(img: Image, ui: int, new: tuple[int, int, int, int], why: str):
    img.patch_words(CONV_MAIN + ui * 16, conv_row(img, ui), list(new), f"ConvTable row {ui}: {why}")


def read_val(img: Image, val: int) -> list[tuple[int, int]]:
    items = []
    for i in range(64):
        ui, sub = struct.unpack_from("<II", img.data, val + i * 8)
        items.append((ui, sub))
        if ui == NA:
            return items  # includes terminator
    raise SystemExit(f"val table 0x{val:X}: no terminator")


def insert_menu_item(img: Image, alloc: Allocator, new_ui: int, after_ui: int, disp_from_ui: int) -> list[dict]:
    """Insert {new_ui, 0} after `after_ui` in every film menu; its disp row copies `disp_from_ui`."""
    done: dict[tuple[int, int], tuple[int, int]] = {}
    report = []
    for desc, (val, disp) in MENU_DESCRIPTORS.items():
        cur_val, cur_disp = img.u32(desc + 0x14), img.u32(desc + 0x18)
        if (cur_val, cur_disp) != (val, disp):
            raise SystemExit(f"descriptor 0x{desc:X} not stock: val 0x{cur_val:X} disp 0x{cur_disp:X}")
        if (val, disp) not in done:
            items = read_val(img, val)
            body, term = items[:-1], items[-1]
            uis = [u for u, _ in body]
            if new_ui in uis:
                raise SystemExit(f"UI {new_ui} already in menu 0x{val:X}")
            pos = uis.index(after_ui) + 1
            src_idx = uis.index(disp_from_ui)
            disp_rows = [img.bytes_at(disp + i * 48, 48) for i in range(len(body))]
            new_items = body[:pos] + [(new_ui, 0)] + body[pos:] + [term]
            new_disp = disp_rows[:pos] + [disp_rows[src_idx]] + disp_rows[pos:]
            val_blob = b"".join(struct.pack("<II", u, s) for u, s in new_items)
            disp_blob = b"".join(new_disp)
            nval = alloc.alloc(val_blob, f"menu val (stock 0x{val:X}) +UI{new_ui}")
            ndisp = alloc.alloc(disp_blob, f"menu disp (stock 0x{disp:X}) +UI{new_ui}")
            done[(val, disp)] = (nval, ndisp)
            report.append({"stock_val": f"0x{val:X}", "new_val": f"0x{nval:X}", "stock_disp": f"0x{disp:X}",
                           "new_disp": f"0x{ndisp:X}", "order": [u for u, _ in new_items[:-1]], "insert_index": pos})
        nval, ndisp = done[(val, disp)]
        img.patch_u32(desc + 0x14, val, nval, f"descriptor 0x{desc:X} val -> new table")
        img.patch_u32(desc + 0x18, disp, ndisp, f"descriptor 0x{desc:X} disp -> new table")
    return report


def read_cap(img: Image, base: int) -> list[bytes]:
    rows = []
    for i in range(64):
        row = img.bytes_at(base + i * 12, 12)
        rows.append(row)
        if struct.unpack_from("<I", row)[0] == NA:
            return rows
    raise SystemExit(f"cap table 0x{base:X}: no terminator")


def add_cap_mode(img: Image, alloc: Allocator, new_mode: int, flags_from_mode: int) -> list[dict]:
    """Append a row for `new_mode` (flags copied from `flags_from_mode`) to all four CapTables."""
    report = []
    for name, slot in CAP_SLOTS.items():
        base = img.u32(slot)
        rows = read_cap(img, base)
        body, term = rows[:-1], rows[-1]
        modes = [struct.unpack_from("<I", r)[0] for r in body]
        if new_mode in modes:
            raise SystemExit(f"{name}: mode {new_mode} already present")
        src = body[modes.index(flags_from_mode)]
        new_row = struct.pack("<I", new_mode) + src[4:]
        blob = b"".join(body + [new_row, term])
        nb = alloc.alloc(blob, f"{name} +mode{new_mode}", align=4)
        img.patch_u32(slot, base, nb, f"{name} slot -> new table")
        report.append({"table": name, "stock": f"0x{base:X}", "new": f"0x{nb:X}", "rows": len(body) + 1})
    return report


def insert_menu_items(img: Image, alloc: Allocator, after_ui: int, items: list[tuple[int, int]]) -> list[dict]:
    """Insert several {new_ui, 0} rows (in order) right after `after_ui` in every film menu.
    items = [(new_ui, disp_from_ui) or (new_ui, disp_from_ui, {word_index: value})]; each disp row is
    copied from its disp_from_ui, then the given 32-bit words are overridden (e.g. 2 = name msg id)."""
    done: dict[tuple[int, int], tuple[int, int]] = {}
    report = []
    for desc, (val, disp) in MENU_DESCRIPTORS.items():
        cur_val, cur_disp = img.u32(desc + 0x14), img.u32(desc + 0x18)
        if (cur_val, cur_disp) != (val, disp):
            raise SystemExit(f"descriptor 0x{desc:X} not stock: val 0x{cur_val:X} disp 0x{cur_disp:X}")
        if (val, disp) not in done:
            vals = read_val(img, val)
            body, term = vals[:-1], vals[-1]
            uis = [u for u, _ in body]
            for it in items:
                if it[0] in uis:
                    raise SystemExit(f"UI {new_ui} already in menu 0x{val:X}")
            pos = uis.index(after_ui) + 1
            disp_rows = [img.bytes_at(disp + i * 48, 48) for i in range(len(body))]
            add_vals = [(it[0], 0) for it in items]
            add_disp = []
            for it in items:
                row = bytearray(disp_rows[uis.index(it[1])])
                for wi, v in (it[2] if len(it) > 2 else {}).items():
                    struct.pack_into("<I", row, wi * 4, v)
                add_disp.append(bytes(row))
            new_items = body[:pos] + add_vals + body[pos:] + [term]
            new_disp = disp_rows[:pos] + add_disp + disp_rows[pos:]
            tag = "+".join(f"UI{it[0]}" for it in items)
            nval = alloc.alloc(b"".join(struct.pack("<II", u, s) for u, s in new_items), f"menu val 0x{val:X} {tag}")
            ndisp = alloc.alloc(b"".join(new_disp), f"menu disp 0x{disp:X} {tag}")
            done[(val, disp)] = (nval, ndisp)
            report.append({"stock_val": f"0x{val:X}", "new_val": f"0x{nval:X}", "new_disp": f"0x{ndisp:X}",
                           "order": [u for u, _ in new_items[:-1]]})
        nval, ndisp = done[(val, disp)]
        img.patch_u32(desc + 0x14, val, nval, f"descriptor 0x{desc:X} val -> new table")
        img.patch_u32(desc + 0x18, disp, ndisp, f"descriptor 0x{desc:X} disp -> new table")
    return report


def add_cap_modes(img: Image, alloc: Allocator, modes: list[tuple[int, int]]) -> list[dict]:
    """Append rows for several (new_mode, flags_from_mode) to all four CapTables in one go."""
    report = []
    for name, slot in CAP_SLOTS.items():
        base = img.u32(slot)
        rows = read_cap(img, base)
        body, term = rows[:-1], rows[-1]
        have = [struct.unpack_from("<I", r)[0] for r in body]
        new_rows = []
        for m, src in modes:
            if m in have:
                raise SystemExit(f"{name}: mode {m} already present")
            new_rows.append(struct.pack("<I", m) + body[have.index(src)][4:])
        nb = alloc.alloc(b"".join(body + new_rows + [term]), f"{name} +modes{[m for m, _ in modes]}", align=4)
        img.patch_u32(slot, base, nb, f"{name} slot -> new table")
        report.append({"table": name, "stock": f"0x{base:X}", "new": f"0x{nb:X}", "rows": len(body) + len(modes)})
    return report


CONV_BKT = 0xE852AC
# Flat (16..19 = ACROS variants, 8..11 = MONO variants) film lists: descriptor -> (val, disp)
QGRID_DESCRIPTORS = {0xEDAAA8: (0xEDEA4C, 0xEC0B78)}            # Q menu grid, row[0] = icon only
BKT_DESCRIPTORS = {0xE8DE3C: (0xEEBED4, 0xEB8558),               # film-sim bracket 1/2/3
                   0xED9EF0: (0xEA75A4, 0xEEA9D8),               # row = {0, big icon, bkt name msg}
                   0xEDBAE8: (0xEA5A18, 0xEB1F54)}


def bkt_conv_row(img: Image, ui: int) -> list[int]:
    return img.words(CONV_BKT + ui * 16, 4)


def set_bkt_conv_row(img: Image, ui: int, new: tuple[int, int, int, int], why: str):
    img.patch_words(CONV_BKT + ui * 16, bkt_conv_row(img, ui), list(new), f"Bkt ConvTable row {ui}: {why}")


def insert_group(img: Image, alloc, descriptors: dict, after_ui: int,
                 items: list[tuple], label: str, share: dict | None = None) -> list[dict]:
    """Generic insert for any val/disp group. items = [(new_ui, src_ui, {word: value}), ...].
    `share` (blob -> address) makes byte-identical new tables (read-only data) be stored once,
    also across calls."""
    done, report = {}, []
    share = {} if share is None else share

    def put(blob: bytes, why: str) -> int:
        if blob not in share:
            share[blob] = alloc.alloc(blob, why)
        return share[blob]
    for desc, (val, disp) in descriptors.items():
        cur = (img.u32(desc + 0x14), img.u32(desc + 0x18))
        if cur != (val, disp):
            raise SystemExit(f"{label}: descriptor 0x{desc:X} not stock ({cur[0]:#x}, {cur[1]:#x})")
        if (val, disp) not in done:
            vals = read_val(img, val)
            body, term = vals[:-1], vals[-1]
            uis = [u for u, _ in body]
            rows = [img.bytes_at(disp + i * 48, 48) for i in range(len(body))]
            if img.u32(disp + len(body) * 48) != 0xFFFFFFFF:
                raise SystemExit(f"{label}: disp 0x{disp:X} terminator not where expected")
            dterm = img.bytes_at(disp + len(body) * 48, 48)
            pos = uis.index(after_ui) + 1
            add_v, add_d = [], []
            for new_ui, src, ov in items:
                if new_ui in uis:
                    raise SystemExit(f"{label}: UI {new_ui} already present")
                r = bytearray(rows[uis.index(src)])
                for wi, v in ov.items():
                    struct.pack_into("<I", r, wi * 4, v)
                add_v.append((new_ui, 0))
                add_d.append(bytes(r))
            nv = body[:pos] + add_v + body[pos:] + [term]
            nd = rows[:pos] + add_d + rows[pos:] + [dterm]
            va = put(b"".join(struct.pack("<II", u, s) for u, s in nv), f"{label} val 0x{val:X}")
            da = put(b"".join(nd), f"{label} disp 0x{disp:X}")
            done[(val, disp)] = (va, da)
            report.append({"group": label, "stock_val": f"0x{val:X}", "new_val": f"0x{va:X}", "new_disp": f"0x{da:X}",
                           "order": [u for u, _ in nv[:-1]]})
        va, da = done[(val, disp)]
        img.patch_u32(desc + 0x14, val, va, f"{label} descriptor 0x{desc:X} val")
        img.patch_u32(desc + 0x18, disp, da, f"{label} descriptor 0x{desc:X} disp")
    return report
