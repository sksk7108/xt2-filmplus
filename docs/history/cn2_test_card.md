# 测试卡 CN2：Classic Neg v2（X-T2 4.41）

构建：`python tools/build_cn2.py`（默认 bkup 2）/ `--bkup 19`
仿真：`python tools/verify_cn2.py build/cn2/ffboot.bin` → ALL PASS（两版都过）
地址依据：`notes/classic_neg_v2_map.md`

| 目录 | bkup | ffboot.bin SHA-256 |
| --- | ---: | --- |
| `build/cn2/` | 2 | `be162c382fa79f5dabc3a9889dde402b1addada6835767d1771cdf5f334e9011` |
| `build/cn2_b19/` | 19 | `37b001b61d0cd7c0c3411ddbb4d7d13c8199350fcef224dce5b1b972b2f5e8dd` |

`ffsys.bin` 与原厂相同。共 123 处修改，每处写入前都核对了原厂字节，见各目录 `manifest.json`。

## 和 v1 的区别

| 项 | v1 | v2 |
| --- | --- | --- |
| 胶片识别 | `[ctx+0x46]==19`（**条件错误**，这是处理模式字段） | mode_jump 写入 `ctx[+0x91]` 槽号（X-H1 架构） |
| preset | 原厂默认（PROVIA 的 0） | 安全 preset 1，辅助表改成 PRO Neg Std |
| 实时取景 | 未接 | LV 栈帧 0x44→0xB4 + pack 56 条 ldrh |
| 调校 | 未接（走默认值） | A→F002，B→F006（PRO Neg Std） |
| EXIF / MakerNote | 未接 | 色彩/tone 走彩色组，FilmMode = 0x800 |
| RAW DevelopPara | 未接 | mode 19 ↔ dev 16 |
| 代码位置 | s6_tail（数据区尾部） | `s6_text` `0x190B470`（与 X-H1 真机代码空洞同构） |
| ConvTable 行 | (19, 1, 19, 2)（ptp/dev 抄成了 VELVIA） | (2 或 19, 0x10, 19, 16) |

## 前置条件

**建议先做完 T2 卡**（`t2_test_card.md`）。T2 验证 bkup 2 能否保存、菜单表放在新空洞里能否正常工作。
CN2 的菜单表放在 v2 已真机验证过的 s6_tail 里；先测 T2，CN2 出问题时才好区分是菜单链路还是成像桩。

## 上机步骤

1. 原厂固件下把胶片设成 PROVIA，关机。
2. 把 `build/cn2/` 里的 `ffsys.bin` 和 `ffboot.bin` 拷到测试卡根目录，
   用 `certutil -hashfile E:\ffboot.bin SHA256` 核对，应为 `be162c38…9011`。
3. 按住 Fn1 + 按下后拨盘开机（约 30 秒）。
4. `胶片模拟` 菜单：CLASSIC CHROME 后面应该**再多一个 CLASSIC CHROME**（名字暂时借用 CC 的），第二个是新胶片。
5. 依次检查：
   - a. 选中第二个，**实时取景**颜色是否变化（应该比 CC 更偏负片：对比更高，红色偏暖，阴影偏青）；
   - b. 拍一张色彩丰富的 JPEG，再切回原厂 CLASSIC CHROME 拍同一场景对比；
   - c. 取景颜色和 JPEG 颜色是否一致；
   - d. 退出菜单再进，光标还停在第二个吗？关机后再从卡启动一次，还在吗？
   - e. 正常使用 3–5 分钟（取景、回放、Q 菜单、连拍几张），会不会死机。
6. （可选，最后做）用 exiftool 看 JPEG：`exiftool -FilmMode -Saturation -ColorMode 文件.JPG`，
   FilmMode 应为 0x800（新版 exiftool 显示 Classic Negative）。
7. **先不要做机内 RAW 转换**：dev 16 是 X-T2 原厂没有的值，其他读取方还没核实。
8. 测完把胶片设回 PROVIA，关机拔卡，用原厂固件开机确认正常。

## 结果判读

| 现象 | 含义 | 下一步 |
| --- | --- | --- |
| 取景和 JPEG 都是 NC 色 | 全链路生效 | 做名称/图标，再加 FX Blue |
| JPEG 是 NC，取景是原厂色 | LV 补丁没生效 | 查 LV 入口/pack 路径（仿真没覆盖 LV） |
| 取景/JPEG 都是原厂色，但不死机 | 槽号没写进 ctx，或成像 ctx 与 mode_jump 的 ctx 不是同一块 | 用 `+0x91` 以外的字节做对照卡 |
| 拍出来偏色很怪、发绿或过曝 | 调校 F006 / 辅助表映射不合适 | 换成 Switch B→F002 的对照版 |
| 选中后跳回第一个 CC 或 PROVIA | bkup/ConvTable/CapTable 不被接受 | 换 `build/cn2_b19/` 再测；对照 T2 结果 |
| 开机黑屏 / 一进菜单就死机 | s6_text 不可执行，或某个桩崩溃 | 记录死机时机（开机/选胶片/拍照），拔电池恢复 |

死机时拔电池、拔卡就能恢复：卡启动不会写 flash。

## 实测结果（2026-12-14）

- `cn2`（bkup 2）和 `cn2_b19`（bkup 19）都能正常拍摄、正常实时取景，无死机。
- 两版颜色差不多（预期如此：两版只差 NVRAM 保存值，成像完全相同）。
- 新胶片和原厂 CC 有区别，但“不是那么纯的 Classic Neg”，别有风味 → **保留为独立胶片，以后另起名字**。
- 结论：`s6_text` 可执行；mode_jump 槽号、3 通道曲线（JPEG+LV）、矩阵链路在真机上生效。
- 关机重开后**仍停在新胶片** → bkup 保存/读回正常。
- exiftool：`FilmMode = Classic Negative`（0x800）→ Switch E 生效。
- 色彩“不纯”的首要怀疑：X-H1 的 NC 是基于 ETERNA 调校（Switch B → F00C，低饱和平调），
  X-T2 没有 ETERNA，v2 改用了 PRO Neg Std（F006），底色不同。其次是 preset1 辅助表也映射到 PNS。
