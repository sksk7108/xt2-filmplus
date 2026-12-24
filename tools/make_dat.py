#!/usr/bin/env python3
"""make_dat.py - turn a camera-tested SD-boot ffboot.bin into a flashable FWUP0010.DAT (X-T2 4.41).

!!! HIGH RISK !!!  Flashing writes the camera's internal flash. A bad image can leave the camera
unable to start (brick). The SD-boot image is the tested artefact; this DAT has NOT been
flash-tested by the authors at the time of writing. Use only after the same ffboot.bin ran
correctly from the SD card, with a full battery, at your own risk.

What it does (nothing is guessed, every step is checked):
  1. Self-test: rebuild the official DAT from the stock image with zero changes; the result must be
     byte-identical to the official FWUP0010.DAT (FFLZ packer, layout and checksum all proven).
  2. Revert FujiMod's 5 SD-preload edits (loader + section table) in the input ffboot.bin, diff it
     against the stock image and require every change to lie inside a DAT region (or the section-5
     page padding up to its section-table load size 0x460000).
  3. Write raw regions back, repack sections 5 and 6 with FFLZ (section 5's unpacked size grows
     from 0x45F35C to 0x460000 when the padding is used), recompute the checksum at 0x20C
     (~ byte sum of the decoded payload 0x25C .. 0x25C + [0x240]), keep the version (4.41).
  4. Round trip: decode the new DAT with the independent decoder of unpack_dat.py; every region
     must equal the input image.
  Without --i-understand-this-can-brick-my-camera nothing is written (dry run).

Usage (from the repository root):
    python tools/make_dat.py                                   # dry run on build/films_v6_fxb3
    python tools/make_dat.py --i-understand-this-can-brick-my-camera
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import time
from pathlib import Path

import fflz
from unpack_dat import method4 as ref_method4   # independent decoder for the round trip

ROOT = Path(__file__).resolve().parents[1]
RECIPE = ROOT / "third_party" / "fujimod" / "xt2-441.recipe.json"
STOCK_DAT_SHA256 = "dd02ec5a862cf0e6f03a519a600ed99435efa442848249945b13ca6d78fabb25"
STOCK_BOOT_SHA256 = "378bedce2fc6176201259ca182d3f4eb14daf9d1ab946777ac7bf7d73d298cb2"
INV = bytes(255 - i for i in range(256))
CK_AT, SIZE_AT, PAYLOAD = 0x20C, 0x240, 0x25C
VER_MAJOR_AT, VER_MINOR_AT = 0x204, 0x208
S5, S5_FULL = "section-5", 0x460000
SECTION_TABLE = 0x950000


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_recipe() -> dict:
    r = json.loads(RECIPE.read_text(encoding="utf-8"))["recipes"][0]
    if r["firmware_id"] != "xt2-441":
        raise SystemExit("recipe is not xt2-441")
    return r


def flash_view(sd_img: bytes, recipe: dict, what: str) -> bytearray:
    """SD-boot image -> what the flash boot loads: undo FujiMod's preload edits."""
    img = bytearray(sd_img)
    for e in recipe["plan"]["edits"]:
        a = e["address"]
        v = struct.unpack_from("<I", img, a)[0]
        if v != e["new"]:
            raise SystemExit(f"{what}: FujiMod preload edit @0x{a:X} is 0x{v:08X}, expected 0x{e['new']:08X}; "
                             "not an SD image built by unpack_dat.py from this recipe")
        struct.pack_into("<I", img, a, e["old"])
    return img


def s5_region(recipe: dict) -> dict:
    return next(r for r in recipe["plan"]["regions"] if r["name"] == S5)


def allowed_ranges(recipe: dict, s5_size: int) -> list[tuple[int, int, str]]:
    out = []
    for r in recipe["plan"]["regions"]:
        n = s5_size if r["name"] == S5 else r["source"]["decoded_size"]
        out.append((r["address"], r["address"] + n, r["name"]))
    return out


def changed_runs(a: bytes, b: bytes, step: int = 0x1000) -> list[tuple[int, int]]:
    if len(a) != len(b):
        raise SystemExit(f"image sizes differ: {len(a)} vs {len(b)}")
    runs: list[tuple[int, int]] = []
    for i in range(0, len(a), step):
        if a[i:i + step] == b[i:i + step]:
            continue
        j, end = i, min(i + step, len(a))
        while j < end:
            if a[j] != b[j]:
                k = j
                while k < end and a[k] != b[k]:
                    k += 1
                if runs and runs[-1][1] == j:
                    runs[-1] = (runs[-1][0], k)
                else:
                    runs.append((j, k))
                j = k
            else:
                j += 1
    return runs


def build_dat(stock_raw: bytes, flash: bytes, recipe: dict, s5_size: int, log) -> tuple[bytes, int, dict]:
    dat = bytearray(stock_raw)
    packed_sizes = {}
    for r in recipe["plan"]["regions"]:
        s, a = r["source"], r["address"]
        off, slot = s["dat_offset"], s["size"]
        if s["compression"] == "raw":
            body = bytes(flash[a:a + slot])
        elif s["compression"] == "method4":
            n = s5_size if r["name"] == S5 else s["decoded_size"]
            t = time.time()
            obj = fflz.pack(bytes(flash[a:a + n]))
            if len(obj) > slot:
                raise SystemExit(f"{r['name']}: packed 0x{len(obj):X} B does not fit its DAT slot 0x{slot:X}")
            packed_sizes[r["name"]] = len(obj)
            log(f"    {r['name']}: 0x{n:X} -> packed 0x{len(obj):X} / slot 0x{slot:X} "
                f"(free {slot - len(obj)} B, {time.time() - t:.1f} s)")
            body = obj + bytes(slot - len(obj))
        else:
            raise SystemExit(f"unsupported compression {s['compression']}")
        dat[off:off + slot] = body.translate(INV)
    size = struct.unpack_from("<I", dat, SIZE_AT)[0]
    ck = ~sum(bytes(dat[PAYLOAD:PAYLOAD + size]).translate(INV)) & 0xFFFFFFFF
    struct.pack_into("<I", dat, CK_AT, ck)
    return bytes(dat), ck, packed_sizes


def round_trip(dat: bytes, flash: bytes, recipe: dict, s5_size: int) -> None:
    size = struct.unpack_from("<I", dat, SIZE_AT)[0]
    ck = ~sum(dat[PAYLOAD:PAYLOAD + size].translate(INV)) & 0xFFFFFFFF
    if ck != struct.unpack_from("<I", dat, CK_AT)[0]:
        raise SystemExit("round trip: checksum at 0x20C does not match the payload")
    for r in recipe["plan"]["regions"]:
        s, a = r["source"], r["address"]
        raw = dat[s["dat_offset"]:s["dat_offset"] + s["size"]].translate(INV)
        if s["compression"] == "raw":
            got = raw
        else:
            n = s5_size if r["name"] == S5 else s["decoded_size"]
            unpacked, packed, pages, page, meth = struct.unpack_from("<5I", raw, 0)
            if (unpacked, page, meth) != (n, 0x4000, 4) or pages != -(-packed // 0x4000):
                raise SystemExit(f"round trip: {r['name']} FFLZ header wrong")
            got, used = ref_method4(raw[20:packed], unpacked)
            if used != packed - 20 or any(raw[packed:]):
                raise SystemExit(f"round trip: {r['name']} stream length / slot padding wrong")
        if got != bytes(flash[a:a + len(got)]):
            raise SystemExit(f"round trip: {r['name']} decodes to different bytes")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build a flashable FWUP0010.DAT from a tested SD-boot ffboot.bin. HIGH RISK.")
    ap.add_argument("--stock-dat", type=Path, default=ROOT / "inputs" / "FWUP0010.DAT")
    ap.add_argument("--stock-boot", type=Path, default=ROOT / "build" / "stock" / "ffboot.bin")
    ap.add_argument("--boot", type=Path, default=ROOT / "build" / "films_v6_fxb3" / "ffboot.bin",
                    help="the SD-boot ffboot.bin that already ran correctly on the camera")
    ap.add_argument("--out", type=Path, default=None, help="output directory (default: <boot dir>_dat)")
    ap.add_argument("--expect-sha256", default=None, help="refuse to write unless the DAT has this SHA-256")
    ap.add_argument("--i-understand-this-can-brick-my-camera", dest="ack", action="store_true",
                    help="actually write the DAT (without it: dry run, all checks, nothing written)")
    a = ap.parse_args()
    log = print
    t0 = time.time()
    recipe = load_recipe()

    log("[1/5] Checking inputs")
    stock_raw = a.stock_dat.read_bytes()
    if sha256(stock_raw) != STOCK_DAT_SHA256:
        raise SystemExit(f"{a.stock_dat} is not the official X-T2 4.41 FWUP0010.DAT")
    stock_boot = a.stock_boot.read_bytes()
    if sha256(stock_boot) != STOCK_BOOT_SHA256:
        raise SystemExit(f"{a.stock_boot} is not the stock unpack (run tools/unpack_dat.py first)")
    boot = a.boot.read_bytes()
    log(f"    stock DAT ok, stock image ok, input {a.boot} sha256={sha256(boot)}")
    ver = (struct.unpack_from("<I", stock_raw, VER_MAJOR_AT)[0], struct.unpack_from("<I", stock_raw, VER_MINOR_AT)[0])
    if ver != (4, 0x41):
        raise SystemExit(f"unexpected DAT version {ver}")

    log("[2/5] Self-test: rebuilding the official DAT from the stock image (must be byte-identical)")
    flash_stock = flash_view(stock_boot, recipe, "stock image")
    s5 = s5_region(recipe)
    s5_stock = s5["source"]["decoded_size"]
    dat0, ck0, _ = build_dat(stock_raw, flash_stock, recipe, s5_stock, log)
    if dat0 != stock_raw:
        raise SystemExit("SELF-TEST FAILED: rebuilt stock DAT differs from the official one; refusing to continue")
    log(f"    PASS: identical to the official DAT (checksum 0x{ck0:08X})")

    log("[3/5] Locating the changes")
    flash_new = flash_view(boot, recipe, "input image")
    runs = changed_runs(flash_stock, flash_new)
    st_entry = struct.pack("<4I", 5, s5["address"], S5_FULL, s5["address"] + S5_FULL)
    if st_entry not in bytes(flash_new[SECTION_TABLE:SECTION_TABLE + 0x400]):
        raise SystemExit("section table: section 5 load size is not 0x460000")
    pad = (s5["address"] + s5_stock, s5["address"] + S5_FULL)
    s5_size = S5_FULL if any(b > pad[0] and e2 <= pad[1] or b < pad[1] and e2 > pad[0] for b, e2 in runs) else s5_stock
    ranges = allowed_ranges(recipe, s5_size)
    per: dict[str, int] = {}
    for b, e2 in runs:
        hit = next((n for lo, hi, n in ranges if lo <= b and e2 <= hi), None)
        if hit is None:
            raise SystemExit(f"change 0x{b:X}..0x{e2:X} lies outside every DAT region; refusing")
        per[hit] = per.get(hit, 0) + (e2 - b)
    log(f"    {len(runs)} changed byte runs, all inside DAT regions: "
        + ", ".join(f"{k} {v} B" for k, v in sorted(per.items())))
    if s5_size != s5_stock:
        log(f"    section-5 padding 0x{pad[0]:X}..0x{pad[1]:X} is used -> unpacked size 0x{s5_stock:X} -> 0x{s5_size:X}")

    log("[4/5] Building the new DAT")
    dat1, ck1, packed = build_dat(stock_raw, flash_new, recipe, s5_size, log)
    round_trip(dat1, flash_new, recipe, s5_size)
    out_sha = sha256(dat1)
    log(f"    round trip PASS, checksum 0x{ck1:08X}, version 4.41 kept")
    log(f"    FWUP0010.DAT {len(dat1)} B sha256={out_sha}")

    log("[5/5] Output")
    if a.expect_sha256 and out_sha != a.expect_sha256.lower():
        raise SystemExit(f"SHA-256 differs from --expect-sha256 {a.expect_sha256}; nothing written")
    if not a.ack:
        log("    DRY RUN: nothing written. Flashing can brick the camera; re-run with\n"
            "    --i-understand-this-can-brick-my-camera to write the DAT (see README).")
        return 0
    out = a.out or a.boot.parent.with_name(a.boot.parent.name + "_dat")
    out.mkdir(parents=True, exist_ok=True)
    (out / "FWUP0010.DAT").write_bytes(dat1)
    (out / "dat_manifest.json").write_text(json.dumps({
        "dat_sha256": out_sha, "dat_size": len(dat1), "checksum_0x20c": f"0x{ck1:08X}",
        "source_ffboot_sha256": sha256(boot), "stock_dat_sha256": STOCK_DAT_SHA256,
        "section5_unpacked": f"0x{s5_size:X}", "packed": {k: f"0x{v:X}" for k, v in packed.items()},
        "changed_runs": len(runs), "changed_bytes": per,
        "warning": "HIGH RISK: flashing modified firmware can brick the camera."}, indent=1), encoding="utf-8")
    log(f"    wrote {out / 'FWUP0010.DAT'}  ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
