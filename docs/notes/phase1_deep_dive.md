# 阶段 1 深挖：NVRAM / ConvTable-CapTable / 文本链路

日期：2026-12-10。全部基于静态解析与跨镜像对照；未连接相机。

## 1. NVRAM 偏移（已解）

### 设置分发器

X-T2 的设置读取分发器在 **0xBEB9A8**：

```
push {r3,r4,fp,lr}
sub  ip, r0, #1
movw r4, #0x475        ; 1141，即设置 ID 1..1142
cmp  ip, r4
ldrls pc, [pc, ip, lsl #2]
```

跳转表在 **0xBEB9C4**，表项 = handler 地址 [已验证]。对照 X-H1 的分发器
0xC06810（`cmp #0x59A`），结构完全一致。

关键设置 ID 的 handler：

| 设置 | ID | X-T2 handler |
| --- | ---: | --- |
| GRAIN | 42 | 0xBEF17C |
| FILM_SIM_SET | 60 | 0xBEEC2C |
| FILM_SIM | 508 | 0xBEEC4C |
| STILLCOLOR | 531 | 0xBEEFA0 |
| SHARPNESS | 532 | 0xBEF050 |
| SHADOW | 534 | 0xBEF118 |

### 读取公式

胶片模拟（508）在 0xBEEC4C：

```
if store == 1:                       ; 另一份存储（flash/默认值）
    base = 0xF7F12C
    return base[page*0x100 + 0x29]
else:                                ; 主存储
    base = [0xBEF384]                ; 运行时 = 0x011937E4
    return base[record*0x1724 + page*0x100 + 5]
```

颗粒（42）：`base[record*0x1724 + page*0x100 + 0xF79]`
StillColor（531）：`base[record*0x1724 + page*0x100 + 0xF74]`
FILM_SIM_SET（60）：`0x0119287C[record*0x1724 + 0x11E]`

结论 [已验证]：

- 主存储基址 **0x011937E4**（RAM/BSS，来自字面量 0xBEF384）。
- 记录步长 **0x1724**，页步长 **0x100**，每记录 7 页。
- 胶片字节在 **页内 +5**，颗粒 **+0xF79**，StillColor **+0xF74**。
- 0x0119287C 是另一组记录（C1–C7/自定义设置相关），步长同为 0x1724，
  0x11B..0x11F 是胶片相关字段区。
- 与 X-H1 不同：X-H1 记录 0x1704，胶片在 +0x242；**不能直接套 X-H1 偏移**。

上机验证建议：用 `ff80 ram dump` 在切换胶片前后各 dump 一次
0x011937E4..0x011937E4+0x1724*2，比较 `+5` 字节即可确认 record/page 的选择。

## 2. ConvTable / CapTable（已解）

### ConvIndex

X-T2 ConvIndex 基址 **0xF99CB0** [已验证]。胶片项：

| UI 项 | 指向 |
| --- | --- |
| 0x264..0x266 | 0xE88854（另一张表，见下） |
| 0x267..0x269 | **0xE8BBB4（Main 胶片转换表）** |
| 0x26C..0x271 | **0xE852AC（Bkt 胶片转换表）** |

注意：X-H1 的 6 个 Main 项都指向同一张 0xF28258；X-T2 的 0x264..0x266
指向 0xE88854，**不是** Main 胶片表。0xE88854 的行是 {UI ID, 0x7FFFFFFE,
0x7FFFFFFE, 值}，更像另一类转换表。阶段 2 不要假设 0x264..0x269 全部是胶片表，
要按菜单描述符确认具体项。

### ConvTable 格式

0xE8BBB4（Main）与 0xE852AC（Bkt）：16 字节/行 = 4×u32
{bkup_id, ptp_id, mode_id, dev_id}；行索引 = UI 值；终止行
`FFFFFFFF FFFFFFFF FFFFFFFF FFFFFFFF` 在第 20 行 [已验证]。

0x7FFFFFFE 表示“该列不支持”，不是行终止符。部分行（如 Main row7/row15）
四列全为 0x7FFFFFFE，是合法的空行。

### CapTable

指针槽与表地址 [已验证]：

| 表 | 指针槽 | 表地址 |
| --- | --- | --- |
| CapMain(0x264) | 0xE7C5F8 | **0xE7BCCC** |
| CapBkt1(0x26C) | 0xE7C888 | **0xE7CBA4** |
| CapBkt2(0x26D) | 0xE7C890 | **0xE7CC70** |
| CapBkt3(0x26E) | 0xE7C898 | **0xE7CD3C** |

格式：12 字节/行 = u32 mode + 8 字节 flags；`0x7FFFFFFE` 终止 [已验证]。
Main 表 16 行，Bkt 表 16 行；X-H1 的 `expand_cap_table` 逻辑可直接迁移。

### 菜单 val/disp 表

机制已确认（X-H1 源码）：val 表 8 字节/项 {u32 ui_id, u32 sub}，disp 表
48 字节/项（12×u32），描述符 +0x14/+0x18 分别指向 val/disp，插入新行只需
同步插两张表并改描述符指针。

X-T2 的具体表地址**尚未定位**：X-H1 的 10 组表前缀在 X-T2 0xE8F9F0 处有
共同命中，但那是通用前缀；需要用菜单描述符或胶片行的唯一 ID 继续锁定。
这是阶段 2 开始前最后一块拼图。

## 3. 文本链路（已解到资源层）

### 资源分布

| 资源 | X-T2 位置 | 说明 |
| --- | --- | --- |
| MSG_EXT | RAM 镜像 **0x541684** | 0xE1xx 编码的 `G_*` 消息，66 字节/项 |
| 主消息度量表 | **0x1E0000** | 10 字节/项，5×u16 宽度；与 X-H1 完全一致 |
| 语言指针数组 | BSS **0x01B462DC** + 0x17F0 | 由 0x180A8E0 初始化 |
| 每语言字形库 | 0x7C7C10 + i×0x14C8 | 约 18 份，0x180F100 初始化 |
| 文本包（flash） | DAT 翻转后 **0x18D0000+** | UTF-16LE，含胶片名与日文翻译 |

MSG_EXT 条目格式（X-H1 源码 `build_msg_ext_entry`）：文本 56 字节（ASCII 用
ord+0xE100，CJK 用 Unicode）+ 5×u16 度量，66 字节/项。

### 已确认

- X-T2 的胶片名（PROVIA、ACROS、PRO Neg. Std、CLASSIC CHROME 等）在 **flash
  文本包**里，不在 MSG_EXT；MSG_EXT 里是 `G_ITEM_COPYRIGHT` 这类通用消息。
- X-T2 没有 `COLOR CHROME`、`FX BLUE`、`ETERNA` 文本。
- 主消息表 0x1E0000 是**度量表**（5 个宽度值），不是文本指针表。
- X-H1 的消息度量函数在 0x29FF8CC：ID≥0xF75 走 MSG_EXT，否则走 0x1E0000；
  X-T2 的对应函数未按字节模式命中，ID 空间/基址需要另行定位。

### 仍开放

- “消息 ID → flash 文本偏移”的索引表尚未定位。文本包内部是字符串与字形数据
  混排，没有明显的绝对指针；大概率存在单独的偏移表或按 ID 顺序的压缩索引。
- 因此新增胶片名称有两条路：
  1. 找到文本偏移表，在 flash 资源层追加字符串（改动面大，但最“原生”）；
  2. 在文本查找/渲染入口挂钩，遇到新 ID 返回 RAM 字符串（xt3-cfw 做法，
     改动面小，推荐先试）。

## 4. 阶段 2 的落地顺序（更新）

1. 先用 0xE7BCCC/0xE7CBA4 的能力表和 0xE8BBB4 的 ConvTable 做“TEST 胶片”：
   新增 UI 值 + ConvTable 行 + CapTable 行，验证菜单可选中、NVRAM 字节按公式变化。
2. 定位菜单 val/disp 表（描述符法），把新行插进 Still Main 和 C1–C7。
3. 文本先走“查找钩子返回 RAM 字符串”，避免改 flash 资源。
4. 再接管曲线构建（0x15703F8 / 0x1570668 / 0x156D348）和矩阵挂钩（0x156FCEC）。
5. 最后做 FX Blue（Stage C 的矩阵增量 + B 曲线增量）。
