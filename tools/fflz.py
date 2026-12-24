"""Fujifilm FFLZ ("method 4") firmware compressor / decompressor.

Python port of tiredboffin/fffw ffcompress/fflz (Go, MIT License,
Copyright 2024-2025 tiredboffin@gmail.com, see third_party/fffw_LICENSE.md).

Format: 20-byte header <5I unpacked, packed (header included), pages, 0x4000, 4>, then tokens.
  token < 0x80 : literal of `token` bytes (1..127)
  token >= 0x80: copy, distance ((t & 0x7F) << 4) | (next >> 4) (1..2047), length next & 0xF (1..15)
The hardware decompressor works on 16 KiB pages, so no token crosses a page boundary.
The packer follows fffw's reproduction of Fujifilm's greedy packer: longest match (3..15) in the
last 2047 bytes, closest to the window end on ties, plus fffw's page rules. A stream end that no
firmware sample covers raises PackError instead of being guessed.
"""
from __future__ import annotations

import struct

HEADER_SIZE = 20
MIN_MATCH = 3
MAX_LIT = 127
LOOKAHEAD = 15
WINDOW = 2047          # usable distance (fffw ring of 2048 with the write slot excluded)
PAGE = 16384


class PackError(ValueError):
    pass


def unpack(buf: bytes, start: int = 0) -> bytes:
    """Decode one FFLZ object at buf[start:]."""
    size, packed, pages, page_size, align = struct.unpack_from("<5I", buf, start)
    if page_size != PAGE or align != 4 or pages != (packed + PAGE - 1) // PAGE or packed < HEADER_SIZE:
        raise ValueError(f"FFLZ header @0x{start:X}: size={size:#x} packed={packed:#x} pages={pages}")
    pos, end = start + HEADER_SIZE, start + packed
    if end > len(buf):
        raise ValueError("FFLZ object exceeds buffer")
    out = bytearray()
    while pos < end:
        t = buf[pos]
        if t & 0x80:
            b = buf[pos + 1]
            dist, length = ((t & 0x7F) << 4) | (b >> 4), b & 0x0F
            if dist == 0 or length == 0 or dist > len(out):
                raise ValueError(f"FFLZ bad copy at 0x{pos:X}")
            p = len(out) - dist
            if dist >= length:
                out += out[p:p + length]
            else:
                for k in range(length):
                    out.append(out[p + k])
            pos += 2
        else:
            if t == 0:
                raise ValueError(f"FFLZ zero literal at 0x{pos:X}")
            out += buf[pos + 1:pos + 1 + t]
            pos += 1 + t
    short = size - len(out)
    if 0 < short <= MAX_LIT and packed % PAGE == 0:
        out += bytes(short)    # the original packer dropped a final all-zero token on a new page
    if pos != end or len(out) != size:
        raise ValueError(f"FFLZ size mismatch: got {len(out):#x}, header {size:#x}")
    return bytes(out)


def pack(data: bytes) -> bytes:
    """Encode data as one FFLZ object (header included)."""
    data = bytes(data)
    n = len(data)
    out = bytearray(HEADER_SIZE)   # header placeholder + written tokens
    held = bytearray()             # last token, written when the next one comes
    st = {"total": 0, "held_start": 0, "held_out": 0}
    lit = bytearray()

    def page_free() -> int:
        return PAGE - (st["total"] + HEADER_SIZE) % PAGE

    def emit(tok: bytes, n_out: int) -> None:
        out.extend(held)
        held.clear()
        st["held_start"] = st["total"] + HEADER_SIZE
        held.extend(tok)
        st["held_out"] = n_out
        st["total"] += len(tok)

    def write_lit(length: int) -> None:   # 0 = all of it
        if length == 0:
            length = len(lit)
        emit(bytes([length]) + bytes(lit[:length]), length)
        del lit[:length]

    def flush_lit() -> bool:
        """Write the pending literal under the page rules; True = deferred to take one more byte."""
        if not lit:
            return False
        free, ln = page_free(), len(lit)
        if free == ln + 2:
            if ln == MAX_LIT:
                write_lit(free - 3)
            return True
        if free < ln + 1:
            write_lit(free - 1)
            if ln == MAX_LIT:
                return True
        write_lit(0)
        return False

    rfind = data.rfind
    pos = 0
    while pos < n:
        lo = pos - WINDOW if pos > WINDOW else 0
        max_l = min(LOOKAHEAD, n - pos)
        mlen = dist = 0
        if max_l >= MIN_MATCH and pos > lo:
            h = rfind(data[pos:pos + MIN_MATCH], lo, pos)
            if h != -1:
                mlen, best = MIN_MATCH, h
                for ln in range(MIN_MATCH + 1, max_l + 1):
                    h = rfind(data[pos:pos + ln], lo, pos)
                    if h == -1:
                        break
                    mlen, best = ln, h
                dist = pos - best
        if mlen < MIN_MATCH:
            lit.append(data[pos])
            if len(lit) == MAX_LIT:
                flush_lit()
            pos += 1
            continue
        if flush_lit():            # a pending literal takes this byte, the match waits
            lit.append(data[pos])
            pos += 1
            continue
        free = page_free()
        if free < 2:
            raise PackError("logic check: fewer than 2 bytes free on the page")
        unmatched = 2 if free == 3 else (1 if free == 4 else 0)
        if unmatched:              # 3 or 4 bytes left: the match's first bytes go out as a literal
            lit.extend(data[pos - dist:pos - dist + unmatched])
            flush_lit()
        ml = mlen - unmatched
        emit(bytes([0x80 | ((dist >> 4) & 0x7F), ((dist & 0x0F) << 4) | (ml & 0x0F)]), ml)
        pos += mlen

    if lit:
        ln, free = len(lit), page_free()
        if free < ln + 1:
            raise PackError(f"stream ends with a {ln}-byte literal that would cross a page (no stock sample)")
        if free == ln + 2:
            raise PackError(f"stream ends with a {ln}-byte literal leaving 1 byte on its page (no stock sample)")
        if flush_lit():
            write_lit(0)

    if held and st["held_start"] % PAGE == 0:
        k = st["held_out"]
        is_copy = bool(held[0] & 0x80)
        if any(data[n - k:]) or not is_copy or k != 2:
            raise PackError("stream ends with a token alone on a new page (no stock sample)")
        st["total"] -= len(held)   # the original packer drops a 2-byte zero copy here
        held.clear()
    out.extend(held)
    packed = st["total"] + HEADER_SIZE
    assert packed == len(out)
    struct.pack_into("<5I", out, 0, n, packed, (packed + PAGE - 1) // PAGE, PAGE, 4)
    return bytes(out)
