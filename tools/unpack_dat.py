#!/usr/bin/env python3
"""Unpack a Fujifilm FWUP*.DAT into SD-boot images (ffboot.bin + ffsys.bin).

Driven entirely by a FujiMod recovery recipe (catalog/recovery/recipes.generated.json).
Every region and the header are checked against the recipe SHA-256, and every
preload edit is applied only after its old value matches.

Usage:
    python tools/unpack_dat.py --dat inputs/FWUP0010.DAT --out build/stock
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RECIPES = ROOT / "third_party" / "fujimod" / "xt2-441.recipe.json"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def invert(data: bytes) -> bytes:
    return bytes(b ^ 0xFF for b in data) if len(data) < 4096 else data.translate(INV_TABLE)


INV_TABLE = bytes(255 - i for i in range(256))


def method4(src: bytes, decoded_size: int) -> tuple[bytes, int]:
    """Fuji method-4: token<128 => literal of `token` bytes; token>=128 => back reference
    distance=((token&127)<<4)|(next>>4), length=next&15, over a 2048-byte history."""
    out = bytearray()
    i = 0
    n = len(src)
    while len(out) < decoded_size:
        if i >= n:
            raise ValueError(f"method4: source exhausted at out={len(out)}")
        t = src[i]
        if t == 0:
            raise ValueError(f"method4: zero-length literal at src={i} out={len(out)}")
        if t < 128:
            if i + 1 + t > n:
                raise ValueError("method4: truncated literal")
            out += src[i + 1:i + 1 + t]
            i += 1 + t
        else:
            if i + 1 >= n:
                raise ValueError("method4: truncated match")
            b = src[i + 1]
            dist = ((t & 127) << 4) | (b >> 4)
            length = b & 15
            if dist == 0 or dist > len(out) or length == 0 or dist > 2047:
                raise ValueError(f"method4: bad back reference at src={i} out={len(out)} d={dist} l={length}")
            p = len(out) - dist
            if dist >= length:
                out += out[p:p + length]
            else:
                for k in range(length):
                    out.append(out[p + k])
            i += 2
    if len(out) != decoded_size:
        raise ValueError(f"method4: overshoot {len(out)} != {decoded_size}")
    return bytes(out), i


def load_recipe(path: Path, firmware_id: str) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else data.get("recipes", [])
    for item in items:
        if isinstance(item, dict) and item.get("firmware_id") == firmware_id:
            return item
    raise SystemExit(f"recipe {firmware_id!r} not found in {path}")


def decode_region(dat: bytes, src: dict, invert_mode: bool) -> bytes:
    off, size = src["dat_offset"], src["size"]
    raw = dat[off:off + size]
    if len(raw) != size:
        raise ValueError("region outside DAT")
    if invert_mode:
        raw = invert(raw)
    comp = src["compression"]
    if comp == "raw":
        return raw
    if comp == "method4":
        # 20-byte container header: unpacked, packed, page_count, page_size(0x4000), method(4)
        unpacked, packed, pages, page_size, meth = struct.unpack_from("<5I", raw, 0)
        if page_size != 0x4000 or meth != 4 or unpacked != src["decoded_size"]:
            raise ValueError(f"method4 header mismatch: unpacked={unpacked:#x} page={page_size:#x} method={meth}")
        if not (20 <= packed <= len(raw)) or pages != -(-packed // 0x4000):
            raise ValueError(f"method4 header packed={packed:#x} pages={pages}")
        body = raw[20:packed]
        out, used = method4(body, unpacked)
        if used != len(body):
            raise ValueError(f"method4 trailing bytes: used {used} of {len(body)}")
        return out
    raise ValueError(f"unsupported compression {comp}")


def pick_region(dat: bytes, region: dict, log) -> bytes:
    src = region["source"]
    errors = []
    for mode in (True, False):
        try:
            data = decode_region(dat, src, mode)
        except ValueError as e:
            errors.append(f"invert={mode}: {e}")
            continue
        if sha256(data) == src["sha256"]:
            log(f"  [ok] {region['name']:<14} @0x{region['address']:08X} size={len(data):>9} {src['compression']:<7} invert={mode}")
            return data
        errors.append(f"invert={mode}: sha mismatch {sha256(data)[:16]}")
    raise SystemExit(f"region {region['name']} failed: " + "; ".join(errors))


def build_header(dat: bytes, pkg: dict) -> bytes:
    candidates = []
    for mode in (True, False):
        hdr = bytearray()
        for part in pkg["header_parts"]:
            chunk = dat[part["dat_offset"]:part["dat_offset"] + part["size"]]
            hdr += invert(chunk) if mode else chunk
        for w in pkg.get("header_words", []):
            struct.pack_into("<I", hdr, w["offset"], w["value"])
        for e in pkg.get("edits", []):
            raise SystemExit("header edits not implemented: " + json.dumps(e))
        if sha256(hdr) == pkg["header_sha256"]:
            return bytes(hdr)
        candidates.append(sha256(hdr)[:16])
    raise SystemExit(f"header sha mismatch: {candidates} expected {pkg['header_sha256'][:16]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dat", required=True, type=Path)
    ap.add_argument("--firmware-id", default="xt2-441")
    ap.add_argument("--recipes", type=Path, default=DEFAULT_RECIPES)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--expect-boot-sha", default=None, help="optional expected ffboot.bin SHA-256")
    args = ap.parse_args()

    log = print
    recipe = load_recipe(args.recipes, args.firmware_id)
    dat = args.dat.read_bytes()
    if len(dat) != recipe["source_size"] or sha256(dat) != recipe["source_sha256"]:
        raise SystemExit("DAT size/SHA-256 does not match recipe source")
    log(f"DAT ok: {args.dat.name} {len(dat)} B sha={recipe['source_sha256'][:16]}...")

    plan = recipe["plan"]
    img = bytearray(plan["size"])
    layout = []
    for region in plan["regions"]:
        data = pick_region(dat, region, log)
        a = region["address"]
        if a + len(data) > len(img):
            raise SystemExit(f"region {region['name']} exceeds image")
        img[a:a + len(data)] = data
        layout.append({"name": region["name"], "start": a, "end": a + len(data)})
    for b in plan.get("bss", []):
        a = b["address"]
        if a + b["size"] <= len(img):
            img[a:a + b["size"]] = bytes(b["size"])
        layout.append({"name": b["name"] + ".bss", "start": a, "end": a + b["size"]})
    for e in plan.get("edits", []):
        old = struct.unpack_from("<I", img, e["address"])[0]
        if old != e["old"]:
            raise SystemExit(f"edit @0x{e['address']:X}: old 0x{old:08X} != 0x{e['old']:08X}")
        struct.pack_into("<I", img, e["address"], e["new"])
        log(f"  [edit] 0x{e['address']:08X}: 0x{e['old']:08X} -> 0x{e['new']:08X}  {e['what']}")

    pkg = recipe["packaging"]
    hdr = build_header(dat, pkg)

    args.out.mkdir(parents=True, exist_ok=True)
    boot_path = args.out / pkg.get("image_filename", "ffboot.bin")
    sys_path = args.out / pkg.get("header_filename", "ffsys.bin")
    boot_path.write_bytes(img)
    sys_path.write_bytes(hdr)
    boot_sha = sha256(img)
    manifest = {
        "firmware_id": args.firmware_id,
        "dat_sha256": recipe["source_sha256"],
        "ffboot_sha256": boot_sha,
        "ffboot_size": len(img),
        "ffsys_sha256": sha256(hdr),
        "layout": sorted(layout, key=lambda r: r["start"]),
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log(f"ffboot.bin {len(img)} B sha256={boot_sha}")
    log(f"ffsys.bin  {len(hdr)} B sha256={sha256(hdr)}")
    if args.expect_boot_sha:
        ok = boot_sha == args.expect_boot_sha.lower()
        log("EXPECTED ffboot sha: " + ("MATCH" if ok else "MISMATCH"))
        return 0 if ok else 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
