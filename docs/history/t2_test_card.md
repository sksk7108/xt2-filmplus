# T2 测试卡：新 NVRAM 值 + 字体空洞（X-T2 4.41）

日期：2026-12-14。由 `tools/build_t2.py` 从 `build/stock`（ffboot SHA `378bedce…`）构建。

## 目的（一次验证两件事）

| 验证点 | 怎么看 |
| --- | --- |
| A. 字体空洞 0x781000..0x78FFC0 运行时可用 | 菜单出现新行、长时间使用不死机 |
| B. bkup=2 能被接受并持久化 | 选中后不跳回；关机重开后光标仍在新行 |

成像不变：新行走原厂 VELVIA（mode 3），没有任何代码钩子。

## 镜像

| 版本 | 目录 | ffboot.bin SHA-256 | 表位置 |
| --- | --- | --- | --- |
| **主测** | `build/t2_fontgap/` | `9112ba8bca233a76de7f6017caebe0432dddc75e2a3219dc803f9a9ad6c7a34f` | font_gap 0x781000 |
| 对照 | `build/t2_s6tail/` | `925acf391d60ee9bd014eba7aaab0c55285702a274700edd22b45acd5dd78dd9` | s6_tail 0x1AA90C0 |

`ffsys.bin` 均为原件 `b1e52216…`。

改动（共 15 处，见各目录 `manifest.json`）：

- ConvTable 0xE8BBD4（row 2）：`(2, —, 2, —)` → `(2, 1, 3, 2)`
- 三组新 val/disp 表：在 CLASSIC CHROME（UI 14）后插入 `{2,0}`，disp 复制 VELVIA 行
- 描述符 0xEE5144 / 0xEEA330 / 0xEBCDF8 / 0xEDB9F4 的 +0x14/+0x18 指向新表

## 上机步骤

0. 原厂开机，把胶片设为 **PROVIA**，关机。
1. FAT32/MBR 测试卡根目录放 `t2_fontgap/ffsys.bin` + `t2_fontgap/ffboot.bin`。
   Windows 校验：`certutil -hashfile E:\ffboot.bin SHA256`。
2. 插卡，按住 **Fn1 + 按下后拨盘**，开机；约 30 秒进画面（秒开 = 没走 SD）。
3. `MENU → 图像质量设置 → 胶片模拟`，预期顺序：
   `PROVIA, Velvia, ASTIA, CLASSIC CHROME, 【Velvia】, PRO Neg.Hi, PRO Neg.Std, ACROS▸, 单色▸, 棕褐色`
4. 选第 5 项（新 Velvia）。退出菜单再进：**光标是否仍在第 5 项**？
5. 拍一张 JPEG；再切到第 2 项（原 Velvia）拍同场景。两张应一致。
6. 再切回第 5 项，**关机（不拔卡）→ 再次 SD 启动** → 进菜单：光标在第几项？
7. 正常使用 3–5 分钟：取景、回放、Q 菜单、翻几页菜单、拍几张（验证空洞稳定）。
8. 设回 **PROVIA**，关机，拔卡，原厂开机确认正常。

若主测在第 3 步就没有新行、或黑屏/死机：换 `t2_s6tail` 重复。

## 记录表（实测后填写）

| 项 | t2_fontgap | t2_s6tail |
| --- | --- | --- |
| SD 启动成功 | | |
| 菜单顺序符合预期 | | |
| 第 4 步光标保持 | | |
| 新行成像 = Velvia | | |
| 第 6 步重启后光标 | | |
| Q 菜单显示 | | |
| 5 分钟内死机/异常 | | |
| 原厂开机正常 | | |

## 结果解读

| 现象 | 含义 |
| --- | --- |
| 全部通过 | 字体空洞可用 + bkup 2 可用 ⇒ 直接进入 Classic Neg v2（bkup 2 / mode 19） |
| 有新行但选中跳回第 2 项 | UI 有 bkup→UI 反查之外的合法性检查，需找 UI 值校验 |
| 第 4 步保持、第 6 步重启丢失 | NVRAM 写入或启动时校验把 2 修正掉了，需看 0xBEEC4C 写路径 |
| fontgap 异常、s6tail 正常 | 字体空洞运行时被占用，放弃该空洞 |
| 两者都异常 | 回退到 v2 已知可用的构型逐项对比 |

万一测试中死机、来不及设回 PROVIA：原厂固件读到 bkup 2 时，ConvTable 第 2 行仍有定义
（隐藏 F1c）。原厂开机后若胶片显示异常，在菜单里重新选 PROVIA 即可。

## 实测结果（2026-12-14）

| 卡 | 结果 |
| --- | --- |
| `t2_fontgap` | **打开胶片菜单即卡死** → font_gap（0x781000..）不可用，已从 `CAVES` 移除 |
| `t2_s6tail` | 胶片菜单打开正常；CC 后面**多出一个 VELVIA**（新行）→ 新 UI 值 2 被菜单接受 |
