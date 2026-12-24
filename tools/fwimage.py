"""Shared helpers for X-T2 4.41 ffboot.bin analysis and patching.

Image address == file offset (load_address 0). All writes go through `patch_*`,
which check the old value first and record every change for the build manifest.
"""
from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

import capstone

try:
    import keystone
except ImportError:  # assembler optional for pure analysis
    keystone = None

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
STOCK_BOOT = WORK / "build" / "stock" / "ffboot.bin"
STOCK_SYS = WORK / "build" / "stock" / "ffsys.bin"
STOCK_BOOT_SHA = "378bedce2fc6176201259ca182d3f4eb14daf9d1ab946777ac7bf7d73d298cb2"
STOCK_SYS_SHA = "b1e52216d083b43b430b2abcb880ebf72ca055c0ff9623d23bc03bddcb539351"

# Loaded (initialized) regions and BSS, taken from the unpack manifest (recipe xt2-441).
def _layout():
    m = json.loads((WORK / "build" / "stock" / "manifest.json").read_text(encoding="utf-8"))
    regions, bss = {}, {}
    for r in m["layout"]:
        (bss if r["name"].endswith(".bss") else regions)[r["name"].removesuffix(".bss")] = (r["start"], r["end"])
    return regions, bss


REGIONS, BSS = _layout()
# Extra RAM ranges that are part of ffboot.bin but not recipe regions; only listed
# here once proven free. Patches outside REGIONS/EXTRA are refused.
#   font_gap: after font library (ends 0x780330), before language fonts (0x790000).
#             Same range X-H1 Ultimate uses as ENTRY2_CAVE (real-camera proven on X-H1).
#             Static check 2026-12-14: 18 literal hits, all ASCII/s16-array false positives.
#             X-T2 real-camera status: UNVERIFIED (test card T2).
EXTRA: dict[str, tuple[int, int]] = {
    "font_gap": (0x00781000, 0x0078FFC0),
    # section-5 page padding after decoded data, inside the section-table load size 0x460000
    "s5_pad": (0x00FB035C, 0x00FB1000),
}

# Caves: zero ranges we may allocate from (start, end). s6_tail is page padding at the
# end of section-6 initialized data (0 code refs); already used by the v2 test on camera.
CAVES = {
    # font_gap REMOVED 2026-12-14: test card T2 (menu tables there) froze the camera as soon
    # as the film menu opened. Not usable on X-T2 (at least not for data read by the UI).
    "s6_tail": (0x01AA90C0, 0x01AAA000),   # camera-proven: v2, T2-s6tail, CN2 menu/cap tables
    # s6_text: zero tail of section-6 .text, right after the strcpy-like helper ending
    # 0x190B468 and before the ctype table at 0x190C000. Byte-identical context to the
    # X-H1 2.15 cave 0x1B218E0..0x1B21FE0 that X-H1 Ultimate runs code from on camera.
    # Same 0x20 safety margin before the table as X-H1.
    # X-T2 camera status: PROVEN EXECUTABLE 2026-12-14 (CN2: LV + JPEG stubs run fine).
    "s6_text": (0x0190B470, 0x0190BFE0),
    # ---- added 2026-12-14. CAMERA-PROVEN 2026-12-14 via films_v2_caves (afb76106…):
    #      s6_head runs the imaging stubs, s5_tail holds MSG_EXT + Q-grid, s6_ro the bracket tables.
    # s6_head: section-6 .text head, after the ctor list (0x13D4020 = -1, 0x13D4024..2C ptrs;
    # 0x13DAD20 walks it DOWNWARD from 0x13D402C). Byte-identical layout to X-H1
    # SEG1_HEAD_CAVE 0x156D040..0x156DFE0 (X-H1 Ultimate runs code there). Zero run
    # 0x13D4030..0x13D5002; same margins as X-H1. 0 refs inside.
    "s6_head": (0x013D4040, 0x013D4FE0),
    # s6_ro: section-6 rodata zero run 0x1972B8E..0x19739A4 (3606 B, same length as X-H1
    # SEG1_RO_CAVE run 0x1BAA7CE..0x1BAB5E4); X-H1 margins applied. Next table starts
    # 0x19739A0 (8 movw/movt refs, outside). 3 literal hits inside = ldrh/strh opcodes.
    "s6_ro": (0x01972BC0, 0x01973980),
    # s5_tail: section-5 .data page padding (decoded data ends 0xFB035C, table load size
    # runs to 0xFB1000 = section-5.bss). Preloaded from ffboot.bin, not zeroed by loader.
    # Starts at 0xFB0580 so 0xFB056B (odd word in a descriptor @0xEE35E0, probably packed
    # u16s) still reads zero even if it were a byte pointer. Data only.
    "s5_tail": (0x00FB0580, 0x00FB0FE0),
    # s5_pad0 (v6-j): rest of the same padding. Stock flash boot only decodes up to 0xFB035C, so no stock
    # code can depend on these bytes (the 0xFB056B worry above is moot). Data only.
    "s5_pad0": (0x00FB0360, 0x00FB0580),
    # ---- added 2026-12-14. s7_mid / s7_text / s7_data CAMERA-PROVEN 2026-12-14 via films_v3_icons
    #      (db088e5d…): GVFF icons there render fine (data). s5_text still UNVERIFIED (unused).
    # s5_text: zero tail of a section-5 .text page; X-H1 SEG0_CODE_CAVE analog (post bytes match
    #          X-H1 0xE79000). Executable candidate. (unused in v3)
    "s5_text": (0x00DF7900, 0x00DF7FE0),
    # s7_mid: section-7 code-region page padding after the veneers, data resumes 0x2782000
    #         (X-H1 analog ends at 0x2A28000).
    "s7_mid": (0x02781060, 0x02781FE0),
    # s7_text: end of the section-7 code region (preceded by a FOURCC table); X-H1 analog 0x2D5E000.
    "s7_text": (0x02A1F2C0, 0x02A1FFE0),
    # s7_data: section-7 data-region tail (reserve).
    "s7_data": (0x02A26400, 0x02A26FE0),
}


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def region_of(addr: int) -> str | None:
    for name, (a, b) in REGIONS.items():
        if a <= addr < b:
            return name
    for name, (a, b) in BSS.items():
        if a <= addr < b:
            return name + ".bss"
    for name, (a, b) in EXTRA.items():
        if a <= addr < b:
            return "extra:" + name
    return None


@dataclass
class Image:
    data: bytearray
    changes: list = field(default_factory=list)

    @classmethod
    def load_stock(cls) -> "Image":
        raw = STOCK_BOOT.read_bytes()
        if sha256(raw) != STOCK_BOOT_SHA:
            raise SystemExit(f"{STOCK_BOOT} is not stock 4.41 (run unpack_dat.py first)")
        return cls(bytearray(raw))

    # ---- reads -------------------------------------------------------------
    def u8(self, a): return self.data[a]
    def u16(self, a): return struct.unpack_from("<H", self.data, a)[0]
    def s16(self, a): return struct.unpack_from("<h", self.data, a)[0]
    def u32(self, a): return struct.unpack_from("<I", self.data, a)[0]
    def words(self, a, n): return list(struct.unpack_from(f"<{n}I", self.data, a))
    def bytes_at(self, a, n): return bytes(self.data[a:a + n])

    def find_all(self, needle: bytes, start=0, end=None, align=1):
        end = len(self.data) if end is None else end
        out, i = [], start
        while True:
            i = self.data.find(needle, i, end)
            if i < 0:
                return out
            if i % align == 0:
                out.append(i)
            i += 1

    def xrefs_word(self, value: int, align=4):
        return self.find_all(struct.pack("<I", value), align=align)

    # ---- writes (checked) --------------------------------------------------
    def patch_bytes(self, a: int, old: bytes | None, new: bytes, why: str):
        cur = self.bytes_at(a, len(new))
        if old is not None and cur != old:
            raise SystemExit(f"patch @0x{a:08X} ({why}): old {cur.hex()} != expected {old.hex()}")
        if region_of(a) is None or region_of(a + len(new) - 1) is None:
            raise SystemExit(f"patch @0x{a:08X} ({why}) outside any mapped region")
        self.data[a:a + len(new)] = new
        self.changes.append({"addr": f"0x{a:08X}", "len": len(new), "old": cur.hex(), "new": new.hex(), "why": why})

    def patch_u32(self, a, old, new, why):
        self.patch_bytes(a, None if old is None else struct.pack("<I", old), struct.pack("<I", new), why)

    def patch_words(self, a, old, new, why):
        self.patch_bytes(a, None if old is None else struct.pack(f"<{len(old)}I", *old),
                         struct.pack(f"<{len(new)}I", *new), why)

    # ---- code --------------------------------------------------------------
    def disasm(self, a: int, n: int = 32) -> str:
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
        out = []
        for ins in md.disasm(self.bytes_at(a, n * 4), a):
            out.append(f"  0x{ins.address:08X}: {ins.bytes.hex():<8}  {ins.mnemonic} {ins.op_str}")
        return "\n".join(out)

    def save(self, out_dir: Path, name: str, notes: dict | None = None) -> str:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "ffboot.bin").write_bytes(self.data)
        (out_dir / "ffsys.bin").write_bytes(STOCK_SYS.read_bytes())
        digest = sha256(self.data)
        manifest = {"build": name, "ffboot_sha256": digest, "ffsys_sha256": STOCK_SYS_SHA,
                    "base": STOCK_BOOT_SHA, "changes": self.changes, "notes": notes or {}}
        (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        return digest


class Allocator:
    """Bump allocator over a zero cave; refuses non-zero bytes (= image not stock)."""

    def __init__(self, img: Image, name: str):
        self.img, self.name = img, name
        self.start, self.end = CAVES[name]
        self.cur = self.start
        if any(img.data[self.start:self.end]):
            raise SystemExit(f"cave {name} is not all-zero; start from a stock image")

    def alloc(self, blob: bytes, why: str, align: int = 16) -> int:
        a = (self.cur + align - 1) & ~(align - 1)
        if a + len(blob) > self.end:
            raise SystemExit(f"cave {self.name} full: need {len(blob)} at 0x{a:X}, end 0x{self.end:X}")
        self.img.patch_bytes(a, bytes(len(blob)), blob, f"[{self.name}] {why}")
        self.cur = a + len(blob)
        return a

    def used(self) -> int:
        return self.cur - self.start

    def free(self) -> int:
        return self.end - self.cur


class MultiAlloc:
    """Try several allocators in order (first one with room wins)."""

    def __init__(self, *allocs: Allocator):
        self.allocs = allocs

    def alloc(self, blob: bytes, why: str, align: int = 16) -> int:
        for a in self.allocs:
            if ((a.cur + align - 1) & ~(align - 1)) + len(blob) <= a.end:
                return a.alloc(blob, why, align)
        raise SystemExit(f"all caves full: need {len(blob)} B for {why}")


def assemble(src: str, addr: int) -> bytes:
    if keystone is None:
        raise SystemExit("keystone-engine not installed")
    ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    enc, _ = ks.asm(src, addr)
    return bytes(enc)


def branch(src: int, dst: int, link=False, cond=0xE) -> int:
    off = (dst - (src + 8)) >> 2
    if not -(1 << 23) <= off < (1 << 23):
        raise ValueError("branch out of range")
    return (cond << 28) | (0xB if link else 0xA) << 24 | (off & 0xFFFFFF)


def zero_runs(img: Image, start: int, end: int, min_len: int = 256, fill: int = 0):
    """Yield (start, length) of runs of `fill` bytes, 16-aligned starts."""
    d = img.data
    i = start
    while i < end:
        if d[i] != fill:
            i += 1
            continue
        j = i
        while j < end and d[j] == fill:
            j += 1
        s = (i + 15) & ~15
        if j - s >= min_len:
            yield s, j - s
        i = j
