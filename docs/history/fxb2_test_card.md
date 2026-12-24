# FB-2 test card — FX Blue as a setting (IQ menu + C1-C7)

Build: `python tools/build_films.py --layout fxb2` -> `build/films_v5_fxb2`
ffboot.bin sha256 = 522c3c33d15d663633b2cb74e2814cc57d2b4f675e48b29dcaa25b0b7ebdc25b (296 changes)
= films_v3_icons + FX Blue matrix stub (level read from main+0xF40) + fxb_menu.py (see its docstring
for every X-T2 address and how it was matched to X-H1 Ultimate Stage C).
FB-1 (films_v4_fxb1, fixed STRONG) camera-proven 2026-12-15: colours OK.

## What is new
- item 0x33 = FX Blue: ConvTable (0xF99E5C[0x33]), NVRAM read 0x13D4F10 / write 0x190BF30 cases,
  C1-C7 copy hook 0xBF54A8 -> 0x13D4F50, whitelist 0xE7E590 +0x33 (in place), profile length 0x80 -> 0x81.
- storage: main+0xF40 (bank 0 read by imaging), C1-C7 profile +0x80 (main+0xFC4+slot*0x100).
- CapTableIndex relocated to s5_text 0xDF7900 (196 entries, FX Blue uses the GRAIN cap table);
  old block 0xE7C50C..0xE7CB2C zeroed and reused for the IQ menu tables.
- IQ menu 0xEB53BC: new row 5 "COLOR CHROME FX BLUE" right after GRAIN EFFECT (key 0x103, node id 0x2BC).
- C1-C7 edit menu 0xECBDEC: new row after GRAIN EFFECT (key 0xD, node id 0x2BD).
- sub menu STRONG / WEAK / OFF (stock grain labels 0x5F3..0x5F5, own help texts 0xC9B..0xC9D).
- Unicorn: write main/C-slot/bank1/clamp/reset and read main/C-slot/default/garbage-clamp all OK.

## First-use caves on this card
- s5_text (unproven): new CapTableIndex — every setting/capability lookup goes through it.
  A bad cave would show up immediately (menus greyed out / odd / freeze at boot or menu).
- old CapTableIndex block (reclaimed): IQ menu tables.

## What to test
1. Boot, open IQ menu: FX Blue row below GRAIN EFFECT; enter it: STRONG / WEAK / OFF + help text.
2. Set STRONG / WEAK / OFF: live view + JPEG blues change (STRONG = same as FB-1 card).
3. Power off/on: setting kept.
4. C1-C7: EDIT/SAVE CUSTOM SETTING -> a C slot -> FX Blue row present; set it, save;
   select that C slot in shooting -> FX Blue follows; "SAVE CURRENT SETTINGS" copies FX Blue;
   reset of a C slot -> FX Blue OFF.
5. Other menus/settings (film sim, grain, DR, WB, Q menu) behave as on v3.
Not done (yet): Q menu / My Menu entry, EXIF tag for FX Blue.
