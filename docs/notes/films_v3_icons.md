# films_v3_icons — own film icons + playback film display (option B)

Build: `python tools/build_films.py --layout icons` -> `build/films_v3_icons`
ffboot.bin sha256 = db088e5d9897f1d950b5ca877b8a8dd7f7927b991fd4102445499b1ec93b79f0 (231 changes)

**Camera result 2026-12-14: all OK** (user: "功能正常").

## Content
- NC Warm EXIF FilmMode = 0x500 (PRO Neg. Std) -> playback shows the PNS icon natively.
- CLASSIC Neg. keeps 0x800; playback conversion 0x2A6A54C maps 0x800 -> index 0xD
  (stub at 0x2A6A5E8), 6 layout functions get a `pred(0xD) ? show(new element)` link
  after BWB (tools/film_playback.py).
- ICO_EXT relocated to s5_tail 0xFB08DC (7 stock + 7 new + empty end), id limit 0xB21 -> 0xB2E
  at 14 sites, base at 4 sites.
- Icons (letters big/small): NC = N/C, NC Warm = N/W.

| id | icon | cave | size |
| --- | --- | --- | ---: |
| 0xB28 | NC.pb36 (menu [4]/[6], playback small) | s6_head | 2460 |
| 0xB29 | NC.q | s6_text | 2512 |
| 0xB2A | NC.menu_big (menu [1], bracket [1]) | s7_data | 2532 |
| 0xB2B | NC.pb60 (playback big layouts) | s7_text | 2532 |
| 0xB2C | NCW.pb36 | s7_mid | 1908 |
| 0xB2D | NCW.q | s7_mid | 1964 |
| 0xB2E | NCW.menu_big | s6_ro | 1980 |

=> caves s7_mid, s7_text, s7_data proven (data). s5_text unused / unverified.

## Cave use after v3 (free bytes)
s6_tail 784 | s6_head 216 | s5_tail 608 | s6_ro 528 | s6_text 416 | s7_mid 84 | s7_text 828 | s7_data 508
s5_text 1760 (unproven). Space is now tight: more films need reclaimed stock tables or new caves.

## Open
- Bracket menu icon still not taken from disp row [1] (keyed elsewhere).
- menu row [4] uses the 0x2CB-based icon (stock CC uses 0x5B5 there; GVFFs differ slightly).
