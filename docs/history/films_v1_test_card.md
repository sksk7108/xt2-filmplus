# 测试卡 films_v1：正式胶片集 + 菜单名称/说明（X-T2 4.41）

构建：`python tools/build_films.py` → `build/films_v1/`（169 处修改）
ffboot.bin SHA-256：`5c1a03bedc6073b66b768a24bb3d3a950d127ee5eb7b58946df3b0bbefac1d72（修正版 v1b）`
仿真：`verify_films.py`（成像链路）ALL PASS；`verify_text.py`（文本表/菜单行）ALL PASS

## 胶片

| 菜单位置 | 名称 | 说明 | 来源 | 图标（暂借） |
| --- | --- | --- | --- | --- |
| CC 后第 1 个 | CLASSIC Neg. | Nostalgic hi-contrast neg. | CN3 槽 2（CC 底子） | CLASSIC CHROME |
| CC 后第 2 个 | NC Warm（暂名） | Warm tones, rich deep blues | CN3 槽 1（PNS 底子） | PRO Neg. Std |

名称/说明改 `tools/build_films.py` 顶部 `FILMS` 即可（每条 ≤ 27 字符）。

## 文本机制（静态+仿真已证）

- MSG_EXT 从 `0x54163C` 迁到 `s6_text`（原 6 条 0xC8E..0xC93 原样保留），追加 0xC94..0xC97。
- 改了 6 处基址、27 处上限 `0xC92→0xC97`、2 处 `0xC91→0xC96`，并在 0xC98 补空结束条目；`0x2759070` 按 X-H1 保留不改。
- 扩展文本不分语言：任何菜单语言下都显示同一串英文。

## 上机检查

1. 胶片菜单：CC 后面是否显示 **CLASSIC Neg.** 和 **NC Warm**，下方说明文字是否正确。
2. 选中 CLASSIC Neg. 拍照，确认颜色 = CN3 第 2 个；NC Warm = CN3 第 1 个。
3. **名称在其他地方显示成什么**（这些地方用的可能是另一套表，本卡没改）：
   - Q 菜单里的胶片项；
   - 拍摄界面的胶片图标/文字（DISP 切换信息显示）；
   - 回放信息页；
   - 自定义设置 C1–C7 里的胶片选项。
   每处请记下：显示正确 / 显示成 CC 或 PNS / 空白 / 乱码。
4. 其他菜单（画质、设置、Wi-Fi/版权等）文字是否都正常（检查文本表迁移没有影响别处）。
5. 关机重开，胶片选择是否保留。

## 实测与修正（2026-12-14）

- 第一版（`bad35b68…`）：CLASSIC Neg. 名称/说明正常、拍摄正常；**光标移到 NC Warm 即卡死**。
- 原因：原厂 MSG_EXT 末尾 0xC93 是空结束条目。`#0xC92` 类上限放行“真实条目+结束条目”，
  `#0xC91` 类（如文本绘制 `0x2752708`：`sub r2,id,#1; cmp r2,#0xC91; bhi → return 0`）只放行真实条目。
  第一版把两类都按“精确值”改成 0xC96/0xC95，结果 0xC97（NC Warm 说明）被绘制函数拒绝 → 返回 0 → 卡死。
- 修正：新条目后补空结束条目 0xC98；`#0xC92` 类 = 最后真实 id（0xC97），`#0xC91` 类 = 最后真实 id − 1（0xC96）。
  `verify_text.py` 增加 [3b] 对 29 个上限点的静态检查。

## 修正版 v1b 实测（2026-12-14）

| 位置 | 结果 |
| --- | --- |
| 拍摄菜单胶片模拟 | CLASSIC Neg. / NC Warm 名称、说明正常，拍摄正常，不再卡死 |
| C1–C7 自定义设置 | 与拍摄菜单一样正常 |
| 其他菜单文字 | 正常（MSG_EXT 迁移无副作用） |
| **Q 菜单胶片项** | **没有新胶片可选** → 另一套 val/disp 表，待补 |
| **回放信息“胶片模拟”** | **空白** → 另一条 mode/FilmMode→名称 的查表，待补 |

## v1c：补 Q 菜单网格 + 胶片包围（2026-12-14）

ffboot.bin SHA-256：`c3d0b92e6016a546652868e2293f2a243098f64debd89fb0a52002a8ecab6442`（182 处修改）
仿真：`verify_films.py` ALL PASS；`verify_text.py` ALL PASS（新增 [5] 检查 Q 网格/包围/包围 ConvTable）

| 新增 | 内容 |
| --- | --- |
| Q 菜单网格 `desc 0xEDAAA8`（val 0xEDEA4C） | CC 后插入 UI 2 / UI 6，图标借 CC / PNS |
| 胶片包围 1/2/3 `0xE8DE3C/0xED9EF0/0xEDBAE8` | 同上，行 = {0, 大图标, 包围名}；包围名 0xC96 “CLASSIC Neg.”、0xC99 “NC Warm” |
| 包围 ConvTable 0xE852AC 行 2 / 6 | (2, NA, 19, 16) / (6, NA, 20, 17)（原厂真实胶片同样 ptp=NA、有 dev） |
| 文本 | MSG_EXT 0xC94..0xC99 + 空结束条目 0xC9A；上限 0xC99 / 0xC98 |

空间：3 张包围表逐字节相同、Q 网格的 val 与包围相同 → 新表按内容共用一份。
**s6_tail / s6_text 现在各只剩 112 B**，图标、回放名称需要新的安全空间。

已知未做：回放信息“胶片模拟”为空。链路：`0x2A6A54C` 把 MakerNote FilmMode 转成回放编号
（0x000→0 … 0x600→0xC，其他→0xFF；X-H1 有 0x700→0xD），存 `[r4+0x39F]`；
`0x2A6CAC8` 读出后交 `0x2A5ED0C` 写入控件状态 `*(0x24318B8)+0x42B`，下游绘制待追。

### 上机检查

1. Q 菜单的胶片项能否切到 CLASSIC Neg. / NC Warm（图标暂为 CC / PNS），切换后拍照颜色是否正确。
2. 拍摄菜单 → 包围设置 → 胶片模拟包围：三个槽里能否选到两款新胶片、名称是否显示；
   用胶片包围拍一组，三张颜色是否对应。
3. 拍摄菜单、C1–C7 照旧正常；其他菜单文字正常。
