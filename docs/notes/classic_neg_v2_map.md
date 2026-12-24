# Classic Neg v2：X-T2 4.41 接入点地址表（静态已核实）

日期：2026-12-14。方法：X-H1 2.15 DAT 解包为 `build/xh1_stock/ffboot.bin`，
用 `tools/xh1map.py`（屏蔽分支/字面量偏移的指令特征匹配）、`tools/xrefs.py`、
`tools/addrrefs.py`、`tools/switches.py` 与 X-T2 `build/stock/ffboot.bin` 对照。
**全部为静态结论，未上机。**

## 0. 修正旧笔记的结论

- 旧笔记的 mode_jump `0xD1DB04` **是错的**（r0 传 mode，只是长得像的 18 项 switch）。
  真正的 mode_jump 是 **`0x157A5D8`**：`r1`=mode，`*r0`=preset，`cmp r1,#0x10`。
- v1 用 `[ctx+0x46]==19` 判断胶片**条件错误**：`[ctx+0x46]` 在矩阵函数和 preset 辅助表函数里
  都与 `0x18` 比较，是某个处理模式字段，不是胶片编号。
- xh1_ultimate 注释里两处不准：Switch A/B 的“ETERNA”其实是 PROVIA 组（A）/ ETERNA（B 的 F00C）；
  preset1 辅助表“Velvia→PRO Neg Hi”的 `F023` 实际是 **PRO Neg Std（preset 6）**。

## 1. 胶片 mode / preset / dev 对照（X-T2）

| mode | 胶片 | preset | Switch A | Switch B | dev (F) |
| ---: | --- | ---: | --- | --- | ---: |
| 0 | PROVIA | 0 (default) | F002 | F000 | 1 |
| 1 | ASTIA | 5 | F002 | F004 | 3 |
| 2 | (空) | 0 | 默认 | 默认 | 默认 |
| 3 | VELVIA | 4 | F002 | F002 | 2 |
| 4 | B&W | 2 | F00E | F00E | 默认 |
| 5 | SEPIA | 3 | F010 | F010 | 10 |
| 6 | (空) | **1** | 默认 | 默认 | 默认 |
| 7–10 | MONO Y/R/G 等 | 2 | F00E | F00E | 6/8/7/9 |
| 11 | PRO Neg Std | 6 | F002 | F006 | 5 |
| 12 | PRO Neg Hi | 7 | F002 | F008 | 4 |
| 13 | CLASSIC CHROME | 8 | F002 | F00A | 11 |
| 14–17 | ACROS N/Y/R/G | 10/12/11/13 | F012 | F012 | 12/14/13/15 |

- mode 1..17 → preset 与 X-H1 完全一致；X-H1 额外有 mode 18 (ETERNA) → preset 9。
- preset 1 只被空槽 mode 6 使用 → 沿用 X-H1 的 `PRESET_MODE_SAFE = 1`。

## 2. ctx 偏移

| 字段 | 偏移 | 证据 |
| --- | --- | --- |
| preset | `+0x52` | 两机型 mode_jump 两个调用点均 `add r0, rX, #0x52`（X-T2 `0x157AC68` / `0x157B3C0`） |
| 自定义槽号 | `+0x91` | 两机型成像代码区（X-T2 `0x1558000–0x1598000`、`0x1670000–0x16F0000`）**0 条**覆盖 +0x91 的访存 |
| mode 字段（调校/EXIF 用） | `[r4/r5/r0 + 0x464]` | X-H1 为 `+0x368` |

## 3. 补丁点（X-T2）

| # | 用途 | 原指令位置 | 原值 | 新 mode 去向 |
| --- | --- | --- | --- | --- |
| 0 | mode_jump 入口清槽 | `0x157A5D8` | `E52DB004` | 清 `[r0,#0x3F]` 后回 `0x157A5E0` |
| 1 | mode_jump 默认分支 | `0x157A5EC` | `b 0x157A68C` | r1=mode-1 ≥18 → slot，preset=1，跳 `0x157A698`（strb r3,[r0]） |
| 2 | Switch A 调校 | `0x16793A8` | `b 0x1679434` | → `0x16793F4`（F002） |
| 3 | Switch B 调校 | `0x167944C` | `b 0x1679528` | → `0x16794C8`（F006，PRO Neg Std；X-T2 无 ETERNA F00C） |
| 4 | Switch C EXIF 色彩 | `0x16C7BD8` | `b 0x16C7C20` | r3=mode-1 → `0x16C7C70`（彩色组） |
| 5 | Switch D EXIF tone | `0x16C8AA4` | `b 0x16C8C48` | → `0x16C8AF8`（PROVIA/PN/CC 组） |
| 6 | Switch E FilmMode | `0x16C912C` | `b 0x16C9174` | r0 = 0x800 + 0x100·(slot-1)，跳返回 `0x16C91C0` |
| 7 | Switch F SetDevelopPara | `0x16E10A8` | `b 0x16E11A8` | `str dev,[r4,#0x21d]`，dev = mode-3（19→16），跳 `0x16E11C8` |
| 8 | Switch G GetDevelopParaFsim | `0x16E18B4` | `b 0x16E19A8` | r3=dev-1 ≥15 → `strb r3+4,[r4,#5]`，跳 `0x16E19C8` |

## 4. preset 1 辅助表（改成 PRO Neg Std = 第 6 列）

| 表 | 引用函数 | 改动 |
| --- | --- | --- |
| `0x196C510` u16×14（= X-H1 `0x1BA3D94`） | `0x156A3E0+0x68` | `[1]` F021→F023 |
| `0x196B860` 5 行×14（= X-H1 `0x1BA30E4`） | `0x156A068`（默认路径） | 行 0..4 第 1 列：F4D7→F4D9, F4E1→F4E3, F4F5→F4F7, F4EB→F4ED, F509→F50B |
| `0x196B720` 5 行×14（X-T2 独有） | `0x156A068`（`[ctx+0x5c]==7` 或 `[ctx+0x46]==0x18`） | F4D7→F4D9, F4E1→F4E3, F4FF→F501, F4EB→F4ED, F513→F515 |

`0x196C52C`（= X-H1 `0x1BA3DB0`）彩色列全是 F021，X-H1 未改，X-T2 也不改。

## 5. 成像（与 X-H1 同构，直接移植）

| 用途 | X-H1 | X-T2 | 对照 |
| --- | --- | --- | --- |
| 单通道曲线构建 | `0x1757390` | `0x15703F8` | 16/16 |
| JPEG 曲线拷贝 | `0x1757600` | `0x1570668` | 16/16 |
| LV 曲线入口 | `0x1754C08` | `0x156D348` | 16/16 |
| LV pack | `0x17548CC` | `0x156D00C` | **230/230**，56 条 ldrh 偏移可原样改 |
| 矩阵挂钩 | `0x1756CA4` | `0x156FCEC` | 12/12，矩阵缓冲 `[fp-0x6c]` |

## 6. 未决 / 风险

- dev 16 是 X-T2 原厂没有的值；`[+0x21d]` 的其他读者（RAW 转换、MakerNote）是否越界待查。
- X-H1 曲线桩还检查 `[ctx+0x51]!=0 && [ctx+0x144]!=1`，X-T2 的 `+0x144` 需核实。
- ctx 可能被整块 memcpy/初始化，`+0x91` 残留风险靠 mode_jump 入口清零 + 仿真验证。
- 新 mode 编号沿用 19（slot = mode-18），与 v1 ConvTable/CapTable 一致。

## 7. 真机结论与参数存储（2026-12-14）

- CN2 真机：菜单、取景、JPEG、保存/重启、MakerNote（Classic Negative）全部通过。`s6_text` 可执行；font_gap 不可用。
- 调校/辅助参数 ID 是**出厂调整数据**的偏移：`0xCE35E4`(u8)/`0xCE35F4`(u16) → `0xCE323C` →
  `*(0x1025344)` = `0x2C68000`（2 MB），由 `0xCE3978` 从 flash 0xD0000 载入，`0xAA55` 校验。
  因此 F00C（ETERNA）等值无法静态得知，CN3 槽 3 用 FilmMode 探针读出。
- UI 2/4/6 的 ConvTable 行在原厂均为 `(u, NA, u, NA)` 占位行，与 X-H1 新胶片所用一致。
