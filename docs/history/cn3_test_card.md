# 测试卡 CN3：同一套 NC 曲线/矩阵 × 三种调校底子（X-T2 4.41）

构建：`python tools/build_cn3.py` → `build/cn3/`
仿真：`python tools/verify_films.py build/cn3/ffboot.bin` → ALL PASS（cn2 / cn2_b19 回归也 ALL PASS）
ffboot.bin SHA-256：`d10ce9ca985dfd90b37384bedaf6461c487a65d5e17df0dbf02bcb37ba962104`（128 处修改）

## 三个槽

| 菜单位置（CC 之后） | 菜单显示为 | 槽 / mode | UI=bkup | preset | 调校 B | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| 第 1 个 | PRO Neg. Std | 1 / 19 | 2 | 1（辅助表→PNS） | F006 | = CN2 的味道（保留版） |
| 第 2 个 | CLASSIC CHROME | 2 / 20 | 6 | 8（CC） | F00A | CC 底子 |
| 第 3 个 | ASTIA | 3 / 21 | 4 | 9（ETERNA 列） | F00C | ETERNA 探针 |

完整菜单顺序：PROVIA, VELVIA, ASTIA, CLASSIC CHROME, **【槽1】【槽2】【槽3】**, PRO Neg Hi, PRO Neg Std, ACROS▸, 单色▸, SEPIA。

## 为什么有探针

调校/辅助参数（F000…F012、F4xx、F02x）不在固件里：`0xCE323C` 读的是 `0x2C68000` 处的 2 MB 缓冲，
开机时 `0xCE49D4` 从**相机自身 flash 的调整区（偏移 0xD0000）**载入，`0xAA55` 校验。
X-T2 原厂 Switch B 恰好跳过了 F00C（X-H1 的 ETERNA），这台机器那里存了什么只能上机读。
槽 3 拍的照片，MakerNote FilmMode = 参数 0xF00C 的原始 u16。

## 上机步骤

1. 原厂固件下把胶片设成 PROVIA，关机；拷 `build/cn3/` 两个文件到卡根目录，核对 SHA-256 `d10ce9ca…2104`。
2. Fn1 + 按下后拨盘开机。
3. 同一场景（最好有肤色、红、绿、蓝天、高光阴影），三脚架或固定构图，依次用：
   原厂 CLASSIC CHROME、槽1、槽2、槽3 各拍一张 JPEG。
4. `exiftool -FilmMode *.JPG`：
   - 槽 1、2 应为 Classic Negative；
   - **槽 3 显示的值就是 F00C 的原始数据**（多半是 Unknown (0x....)），请把这个数字发给我。
5. 测完设回 PROVIA，关机拔卡。

## 判读

| 槽 3 的 FilmMode | 含义 |
| --- | --- |
| 0xFFFF 或 0x0000 | 这台机器调整区里没有 ETERNA 调校；槽 3 颜色不可信 |
| 和槽 1/2 读到的调校值风格相近的数（如 0x0Bxx/0x1xxx） | 很可能有真实 ETERNA 数据 → 槽 3 就是“纯” CN 的候选 |
| 0x800 / Classic Negative | 探针没生效（不应出现） |

槽 3 如果画面明显异常（大面积偏色/全黑/全白），不代表有危险：只是这组参数无效，换回别的胶片即可。

## 实测结果（2026-12-14）

- 槽 1（PNS 底子）：像 NC 加了强 FX Blue，蓝色更浓郁，整体偏暖，饱和度最高。→ **保留为另一款胶片，名字待定。**
- 槽 2（CC 底子）与槽 3 差别不大，饱和度比槽 1 低。→ **槽 2 定为正式 Classic Neg（NC）。**
- 三者高光都还不够“NC”（NC 高光应偏品红），色彩细调暂缓。
- exiftool：槽 1、2 = Classic Negative；**槽 3 FilmMode 为空**（Switch E 返回 0xFFFF = 不写标签，
  与原厂黑白胶片相同）→ 这台机器调整区 0xF00C = 0xFFFF（未写入）→ **X-T2 没有 ETERNA 调校数据**，探针槽撤掉。
- 槽 3 与槽 2 观感相近：无效的 F00C 被当作“无调校”，preset 9 列也没带来可见差别。
