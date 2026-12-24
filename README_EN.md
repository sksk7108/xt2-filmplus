# xt2-filmplus: extra film simulations for the Fujifilm X-T2 (stock 4.41)

[中文](README.md) | **English**

> ⚠️ **Disclaimer**
>
> - This repository contains **no Fujifilm firmware**, only Python build scripts. Download the official X-T2 4.41 firmware `FWUP0010.DAT` from Fujifilm and build the SD boot image on your own computer.
> - Unofficial personal research, not affiliated with FUJIFILM Corporation.
> - **SD card boot is strongly recommended**: it does not write the camera's flash; remove the card and the camera runs stock firmware again.
> - A tool to turn the image into a flashable `FWUP0010.DAT` is included, but **flashing is HIGH RISK**: the camera may no longer start (brick), settings may be lost, the warranty is void. The v6-j DAT has been flash-tested on one X-T2 only. Use at your own risk.

## Build

Python 3 (tested 3.13.8) plus:

```sh
pip install capstone keystone-engine   # tested: capstone 5.0.7, keystone-engine 0.9.2
```

1. Put `FWUP0010.DAT` and `xh1_ultimate_config.json` in `inputs/` (see `inputs/README.md`).
2. `python tools/unpack_dat.py --dat inputs/FWUP0010.DAT --out build/stock`
3. `cd tools && python build_films.py`

| File | SHA-256 |
| --- | --- |
| `build/stock/ffboot.bin` | `378bedce2fc6176201259ca182d3f4eb14daf9d1ab946777ac7bf7d73d298cb2` |
| `build/films_v6_fxb3/ffboot.bin` (release v6-j, 326 changes) | `7e8694979290aa8d77b5192a2b305fa2e62b49f991a37e02e810d9a221bb838c` |
| `ffsys.bin` | `b1e52216d083b43b430b2abcb880ebf72ca055c0ff9623d23bc03bddcb539351` |

Optional builds, each in its own directory:

- `--no-fn` -> `build/films_v6_fxb3_nofn/`: without FX Blue on the Fn buttons (`6565029c…8674`).
- `--no-root-hook` -> `build/films_v6_fxb3_nohook/`: diagnostic, the Fn FX Blue key opens the grain popup (`7db292b8…e515`).

## Features (camera-tested, v6-j: SD boot and flashed)

| Feature | Details |
| --- | --- |
| CLASSIC Neg. | Film menu, C1–C7, Q menu, film bracketing, EXIF FilmMode 0x800, own icons |
| NOSTALGIC Neg. | Same integration, EXIF FilmMode 0xA00, own icons |
| Color Chrome FX Blue | OFF / WEAK / STRONG in the image quality menu, saved in C1–C7 |
| FX Blue on an Fn button | Replaces "Playback" in the Fn function list; opens a live-preview popup like Grain Effect |

Not done: own Fn list icon for FX Blue, FX Blue in the Q menu.

**v6-j vs v6-i:** v6-i booted fine from SD but, once flashed, sometimes booted to a black screen. On a flash cold boot the loader only loads sections 0/3/4/5; sections 6/7 are loaded later by section-5 code. v6-i had FX Blue's NV read/write/copy stubs, ConvTable and CapTables in section 6, which section-5 code uses while restoring settings at boot. v6-j moves all of them into section 5 (CapTableIndex grows in place). Do not flash the old v6-i DAT (`43e81899…41f2`). Details: [docs/KEY_FINDINGS.md](docs/KEY_FINDINGS.md) section 2.2.

## SD boot

1. MBR + FAT32 card in **slot 1** (slot 2 empty); copy `ffsys.bin` and `ffboot.bin` to the root.
2. Camera off, card in, USB unplugged. Hold **rear command dial (pressed) + Fn1** and switch on. SD boot takes about 30 s.
3. To go back: set a stock film simulation and FX Blue OFF, power off, remove the card. If it hangs, remove battery and card.

## Flashing (HIGH RISK, flash-tested on one camera)

SD boot working does **not** prove the flashed firmware works (see above). If you change the code, check section-5 cross-references into sections 6/7 before flashing.

```sh
python tools/make_dat.py                     # dry run: all checks, nothing written
python tools/make_dat.py --i-understand-this-can-brick-my-camera \
    --expect-sha256 472d1434f4bf92d2882a51b035ef9373047b7daac4e5e069a3f09aee7b69d30c
```

Output `build/films_v6_fxb3_dat/FWUP0010.DAT`. The tool rebuilds the official DAT byte for byte from the stock image first (self-test), checks that every change lies inside a firmware region, repacks sections 5/6 with `tools/fflz.py`, recomputes the checksum at 0x20C, and decodes the result again with an independent decoder.

Flash with Fujifilm's procedure: full battery, settings backed up, the official 4.41 DAT kept on another card for recovery. Card in slot 1 with only `FWUP0010.DAT` in the root (do not rename), hold **DISP/BACK** while switching on, confirm, and do not touch the camera until it restarts. Afterwards test cold boots: battery out for 5+ minutes, then power on, several times. The updater accepts target version >= current version: 4.41 -> modified 4.41 is camera-tested; going back to the official 4.41 uses the same check but was not tested separately.

## Credits

xt3-cfw (MIT) icon code, Lato Bold (OFL 1.1), FujiMod recipe excerpt (GPL-2.0), X-H1 Ultimate NC/NN curves and matrices (not redistributed), fffw (MIT) DAT format research. See the table in [README.md](README.md).

## License

Code in `tools/` is released under [GPL-2.0](LICENSE). Files in `third_party/` keep their own licenses.
