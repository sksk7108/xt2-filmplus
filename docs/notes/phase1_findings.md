# 阶段 1 结果：X-T2 4.41 可分析镜像与核心地址表

日期：2026-12-09。所有结论基于本机对官方 DAT 的静态解析与跨镜像字节/指令对照；
未连接相机、未写卡、未刷机。置信度标注：**[已验证]** 有哈希或逐字节证据，
**[推断]** 结构/指令序列一致性较高但未上机。

## 1. 输入与产物

| 文件 | 大小 | SHA-256 |
| --- | ---: | --- |
| `FWUP0010.DAT`（X-T2 4.41） | 53,543,964 | `dd02ec5a862cf0e6f03a519a600ed99435efa442848249945b13ca6d78fabb25` |
| `out/ffboot.bin`（RAM 镜像） | 46,505,984 | `378bedce2fc6176201259ca182d3f4eb14daf9d1ab946777ac7bf7d73d298cb2` |
| `out/ffsys.bin`（DDR 头） | 2,048 | `b1e52216d083b43b430b2abcb880ebf72ca055c0ff9623d23bc03bddcb539351` |
| `out/ffboot.elf`（Ghidra 用） | 25,528,804 | 省略 |

`ffsys.bin` 的哈希与 FujiMod 配方中的 `packaging.header_sha256` **完全一致** [已验证]。
10 个镜像分区全部按配方 SHA-256 校验通过，5 处 FujiMod 预加载补丁均通过旧值检查 [已验证]。

复现：

```sh
cd xt2-work
python unpack_dat.py --dat ../FWUP0010.DAT --firmware-id xt2-441 --out out
```

对照镜像（X-H1 2.15）：

```sh
python unpack_dat.py --dat ../refs/FWUP0015.DAT --firmware-id xh1-215 --out out_xh1
```

X-H1 `ffsys.bin` 哈希 `d9fc088f...` 与 xh1_ultimate 文档一致；`ffboot.bin` 哈希与旧发布
（`fb00fe1a...`）不同，判断是 FujiMod 恢复配方版本差异，**代码与数据区在本文用到的
地址上逐字节一致** [已验证]。因此本文的函数对照仍成立，但不要把这份 X-H1 镜像直接
喂给 xh1_ultimate 的补丁脚本。

## 2. 镜像布局（配方 `xt2-441`）

| 段 | RAM 地址 | 大小 | DAT 来源 |
| --- | --- | ---: | --- |
| loader | 0x00000000 | 262,144 | 0x2021C raw |
| section-0 | 0x00040000 | 113,408 | 0x6025C raw |
| section-1 | 0x001E0000 | 4,313,740 | 0x1270A9C raw |
| section-2 | 0x006F0000 | 590,640（字体库） | 0x1830A9C raw |
| section-3 | 0x00950400 | 243,456 | 0x13025C raw |
| section-4 | 0x00A50400 | 243,456 | 0x1B025C raw |
| section-5 | 0x00B51000 | 4,584,284 | 0x23025C method4 |
| section-6 | 0x013D4000 | 7,168,000 | 0x44025C method4 |
| section-7 | 0x024B7000 | 8,007,680 | 0x82025C raw |
| section-table | 0x00950000 | 1,024 | 0x12025C raw |

section-6 是主应用代码区（本文所有函数都在这段）；section-2 是字体库。

## 3. 跨镜像函数映射（X-H1 2.15 → X-T2 4.41）

| 角色 | X-H1 地址 | X-T2 地址 | 证据 |
| --- | --- | --- | --- |
| 22 点曲线加载器 | 0x01751164 | **0x01569BE4** | 12 字节逐字节一致 + 索引数学一致 [已验证] |
| 胶片曲线 ID 表 | 0x01BA3170 | **0x0196B8EC** | 22×9 u16，**内容逐项完全一致** [已验证] |
| 单通道曲线构建 | 0x01757390 | **0x015703F8** | 16 字节逐字节一致 [已验证] |
| 静态照片曲线拷贝 | 0x01757600 | **0x01570668** | 16 字节一致，且 `bl 0x15703F8` [已验证] |
| LiveView 曲线入口 | 0x01754C08 | **0x0156D348** | 唯一调用 0x15703F8 的两个点之一，函数形状一致 [已验证] |
| 矩阵加载挂钩点 | 0x01756CA4 | **0x0156FCEC** | 16 字节逐字节一致 [已验证] |
| 胶片模式跳转 | 0x01761784 | **0x00D1DB04**（推断） | `sub rX,rX,#1; cmp rX,#0x11; ldrls pc,[pc,rX,lsl#2]` + 18 项表 [推断] |
| 配置/资源字节读取 | 0x00D23A88 | **0x00CE323C** | 相同代码形状；`ldrb [base+id]` [已验证] |
| 配置/资源 u16 读取 | 0x00D23D28 | **0x00CE35F4** | 相同代码形状 [已验证] |
| 配置基址指针 | — | **0x01025344** | 读取器统一引用 [已验证] |
| 曲线辅助表 | 0x01BA30E4 / 0x01BA3D94 | **0x0196B720 .. 0x0196C600** | 24 字节块逐字节一致 [已验证] |

关键含义：

- **曲线 ID 表与曲线辅助表在 X-H1/X-T2 上完全相同**。这说明两机共用同一套曲线数据
  体系，X-H1 的曲线/矩阵接入经验可以直接迁移。
- 曲线 ID 表有 22 行，而 X-T2 原厂只暴露 15 行；mode 16–22 的 ID（61691–61752）
  也在表里，但曲线数据是否全部有效仍需上机验证。
- 新曲线不要写 flash 里的 2 MB 资源库，应该像 X-H1 一样放到 RAM 空洞，并挂钩
  `0x15703F8` / `0x1570668` / `0x156D348` 这条链。[推断：资源库很可能来自机身内部 flash]

## 4. 胶片模式与 UI 枚举

固件保留了调试符号名，`MODE_FSIM_*` 顺序（0xDFB668 起）[已验证]：

```
0 STD  1 F1b  2 F1c  3 F2  4 B_AND_W  5 SEPIA  6 CHROME
7 MONO_N  8 MONO_R  9 MONO_Y  10 MONO_G
11 NEGA_COL_1  12 NEGA_COL_2  13 CLASSIC_CHROME
14 ACROS_N  15 ACROS_R  16 ACROS_Y  17 ACROS_G
MODE_FSIM_NUM = 18
```

UI 值名称派发函数在 **0xB7B710**（0 → `UI_FILM_SIM_STD`，…，末尾是 `VAL_MAX/
IGNORE_SET/BACKUP_GET`）。胶片菜单文本标识 `X_REC_D_MENU_FS_*` 的引用点在
**0xBA0218**（公共尾 0xBA5DA8）；NVRAM 备份字段名 `BKUP_*` 的派发在
**0xB84CBC / 0xB84E48**。

## 5. 设置与 NVRAM

- `UI_SETP_FILM_SIM = 508`、`UI_SETP_FILM_SIM_SET = 60`、`UI_SETP_GRAIN = 42`、
  `UI_SETP_STILLCOLOR = 531`、`UI_SETP_LANGUAGE = 72`（来自
  `ui-setting-names.generated.json`）。
- 配置读取器 `0xCE323C` 对普通 ID 直接做 `base[id]`；对 `0x1Axxxx`/`0x1Cxxxx`
  先经 `0xCE31B8` → `0xCFB4B8` 映射。
- NVRAM Main 记录：block 990，4096 B；默认值 blob 在镜像 **0xF98000**，3700 B，
  `defaults_offset=260`，`parity_offset=3964`。
- **[未解决]** 胶片模拟在 Main 记录里的确切字节偏移。X-H1 的 `Main+0xF20/+0xF21`
  不能直接套用（X-T2 记录更小）。下一步应跟踪 508/60 这两个 ID 的读写调用链，
  或上机用 `ff80 ram dump` 对照菜单切换前后差异。

## 6. UI 文本资源

完整 DAT 按位取反后，**0x18D0000–0x1930000** 是 UTF-16LE 的 UI 文本包 [已验证]：

- 找到：`CLASSIC CHROME`、`PRO Neg. Hi`、`PRO Neg. Std`、`ACROS`、`MONOCHROME`、
  `SEPIA`、`GRAIN EFFECT`。
- 找不到：`COLOR CHROME`、`CHROME FX`、`FX BLUE`、`ETERNA`、`CLASSIC Neg.`、
  `NOSTALGIC Neg.`、`REALA ACE` ⇒ 确认 X-T2 4.41 **没有** CCE/FX Blue/ETERNA [已验证]。
- 该文本包**不在 RAM 镜像**里，而在 DAT 的 flash 资源分区。也就是说，新增胶片名称
  不能像 X-H1 那样直接改镜像里的 MSG 表，需要在文本查找处挂钩返回 RAM 字符串，
  或让 SD 启动层覆盖该 flash 资源。这是阶段 2 必须先定的架构点。

## 7. 阶段 2 建议的第一步

1. 先做“TEST 胶片”管线验证：把 PROVIA 的曲线 ID 行复制到一个未用模式槽，
   在菜单/转换表里加一行，不改颜色，只验证“能选、取景不变、直出正常”。
2. 再接管 `0x15703F8` 的曲线构建：用 RAM 空洞提供 NC 的三通道曲线，验证取景实时变化。
3. 最后加名称/图标/EXIF，并处理 `0x156FCEC` 的矩阵挂钩（需要先还原该函数的寄存器契约）。
4. FX Blue 按 X-H1 Stage C 的“矩阵增量 + B 曲线增量”方案实现，参数可直接取
   `xh1_ultimate_config.json` 的 `stage_c`。

## 8. 风险与未决

- 矩阵挂钩点 `0x156FCEC` 只是指令级命中；其前后寄存器/栈布局仍需完整反汇编确认。
- mode 16–22 的曲线 ID 存在，但数据有效性未知；不要假设它们就是 ETERNA/NC。
- 文本查找链、菜单表（CapTable/ConvTable）尚未定位；这是新增胶片 UI 的主要工作量。
- 所有真机测试仍走 SD 卡，不刷机；每次上机前把胶片设回原厂值。
