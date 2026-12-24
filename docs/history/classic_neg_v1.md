# Classic Neg v1（X-T2 4.41）

输出：`out_cn/ffboot.bin` + `out_cn/ffsys.bin`
SHA-256：`62a183ef10237f9bed2ac1422b5325556bbda74c37ec6994644cd97d031e4225`

这是第一版真实胶片补丁：新 mode 19，接管 JPEG 的 3 通道曲线和 3×3 矩阵。
**LV 预览尚未接管**（LV 入口栈帧只有 0x44，3 通道 168B 拷贝会溢出），
所以预览可能仍是原厂颜色；请以**拍出来的 JPEG** 为准。

## 改了什么

| 位置 | 内容 |
| --- | --- |
| ConvTable 0xE8BBB4 第 2 行 | `(2, 0x7FFFFFFE, 2, 0x7FFFFFFE)` → `(19, 1, 19, 2)` |
| CapTable 四张表 | 追加 mode 19 行；flags 用 X-H1 验证值 |
| 菜单 val/disp（三份） | UI 2 插到 UI 14（CLASSIC CHROME）之后；disp 复制 Classic Chrome 行 |
| 0x1570668（still copy） | 改为跳到 3 通道 still 拷贝桩 |
| 0x15703F8 曲线构建 | 由 still 桩调用原厂构建后，若 `[ctx+0x46]==19` 覆盖为 NC 三通道曲线 |
| 0x156FCEC 矩阵挂钩 | 若 `[r5+0x46]==19`，把 NC 3×3 Q10 矩阵写入矩阵缓冲 |
| 数据 | NC `curves_rgb`（3×28 u16）+ `matrix_q10`（9×s16），来自 `xh1_ultimate_config.json` |

没有修改 mode_jump；mode 19 走原厂默认分支返回安全 class，曲线/矩阵桩按
上下文里的胶片模式 19 识别。

## 上机步骤

1. 把 `out_cn/ffsys.bin` 和 `out_cn/ffboot.bin` 复制到 FAT32/MBR 测试卡根目录，
   核对 SHA-256。
2. 关机插卡，按住 **Fn1 + 按下后指令拨盘** 开机（约 30 秒）。
3. `MENU → 图像质量设置 → 胶片模拟`，应看到**连续两个 CLASSIC CHROME**。
   第二个（后一个）是新行。
4. 选中第二个 CLASSIC CHROME，拍一张**色彩丰富**的 JPEG（红绿、高反差场景）。
5. 再切回原厂 CLASSIC CHROME 拍一张同场景，对比两张 JPEG。
   预期新行：更高对比、更浓的红/绿、经典负片观感。
6. 测完把胶片设回原厂值（如 PROVIA），关机拔卡，再开机回原厂。

**不要刷机；保留原厂恢复卡。**

## 可能结果

| 现象 | 含义 | 下一步 |
| --- | --- | --- |
| 菜单两个 CLASSIC CHROME，选中后停留 | UI/ConvTable/CapTable 接受 mode 19 | 看 JPEG 是否 NC；是则成功 |
| 选中后跳回第一个 CLASSIC CHROME | UI 不接受 bkup 19 | 需要补 UI 值合法性/名称表 |
| 预览是原厂色，JPEG 是 NC | 正常，v1 只接了 JPEG 路径 | 下一步接 LV 预览 |
| 预览和 JPEG 都是原厂色 | 曲线/矩阵桩没命中，或 ctx mode 不是 19 | 检查 ctx[+0x46] 与钩子 |
| 黑屏/死机 | mode 19/CapTable/ConvTable 过于激进 | 回到 `out_test` 的 TEST 镜像，继续调试 |

## 未做（后续）

- LV 预览路径（需要给 LV 入口准备 168B 缓冲或单独桩）。
- EXIF FilmMode（0x800）和校准/DevelopPara 的 switch 映射。
- 名称/图标（当前复用 CLASSIC CHROME 的 disp 行）。
- bkup 19 的 UI 合法性/持久化补丁。
