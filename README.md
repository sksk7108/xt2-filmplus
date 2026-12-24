# xt2-filmplus：Fujifilm X-T2 胶片模拟扩展（基于原厂 4.41）

**中文** | [English](README_EN.md)

> ⚠️ **免责声明与版权说明**
>
> - 本仓库**不包含任何富士胶片（FUJIFILM）原厂固件**，只提供 Python 构建脚本。用户需要自己从富士官网下载 X-T2 4.41 固件 `FWUP0010.DAT`，在自己电脑上生成 SD 卡启动用的测试镜像。
> - 本项目是非官方的个人研究成果，与 FUJIFILM Corporation 没有任何关系。
> - **强烈建议只用 SD 卡启动**：不改写机身闪存，拔卡即回到原厂固件。
> - 本项目也提供把 SD 卡镜像转成刷机包 `FWUP0010.DAT` 的工具，但**正式刷写机身固件风险很高**：可能导致相机无法开机（变砖）、设置丢失，并失去官方保修。v6-j 刷机包只在作者的一台 X-T2 上实机刷写测试过，不保证在你的机身上同样安全。
> - 运行任何修改过的固件，一切后果由使用者自行承担。

---

## 一、三步本地构建

需要 Python 3（测试版本 3.13.8）和两个第三方库：

```bash
pip install capstone keystone-engine   # 测试版本：capstone 5.0.7、keystone-engine 0.9.2
```

`capstone` 用来反汇编原厂代码、定位补丁位置，`keystone-engine` 用来汇编补丁代码。

### 第 1 步：准备输入文件

把下面两个文件放进 `inputs/`（详见 [inputs/README.md](inputs/README.md)）：

| 文件 | 来源 | SHA-256 |
| --- | --- | --- |
| `FWUP0010.DAT` | 富士官网，X-T2 固件 Ver.4.41（53,543,964 B） | `dd02ec5a862cf0e6f03a519a600ed99435efa442848249945b13ca6d78fabb25` |
| `xh1_ultimate_config.json` | [X-H1 Ultimate](https://github.com/cescqh-cloud/xh1_ultimate)（commit 4d35a1c） | `817f87feef70558a68da9bdfeed03ca4e84066b60757da93225e8b3fab7a652a` |

X-H1 Ultimate 仓库没有许可证文件，所以这份配置不随本仓库分发，需要自己下载。构建时会校验两个文件的哈希；不一致只给警告，但产物将和下表的哈希对不上。

### 第 2 步：解包原厂固件

```bash
python tools/unpack_dat.py --dat inputs/FWUP0010.DAT --out build/stock
```

解包按 FujiMod 的 `xt2-441` 配方进行，每个分区都会校验 SHA-256，并打上 FujiMod 的 SD 卡预加载补丁。

### 第 3 步：构建

```bash
cd tools
python build_films.py
```

生成的文件在 `build/films_v6_fxb3/`：`ffboot.bin`、`ffsys.bin`，以及记录全部改动（地址、原字节、新字节、原因）的 `manifest.json`。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `build/stock/ffboot.bin`（原厂解包） | 46,505,984 | `378bedce2fc6176201259ca182d3f4eb14daf9d1ab946777ac7bf7d73d298cb2` |
| `build/films_v6_fxb3/ffboot.bin`（**正式版 v6-j**，326 处改动） | 46,505,984 | `7e8694979290aa8d77b5192a2b305fa2e62b49f991a37e02e810d9a221bb838c` |
| `build/films_v6_fxb3/ffsys.bin` | 2,048 | `b1e52216d083b43b430b2abcb880ebf72ca055c0ff9623d23bc03bddcb539351` |

可选版本（输出到单独目录，不会覆盖正式版）：

| 命令 | 输出目录 | 说明 | `ffboot.bin` SHA-256 |
| --- | --- | --- | --- |
| `python build_films.py --no-fn` | `build/films_v6_fxb3_nofn/` | 不带 Fn 键 FX Blue（314 处改动） | `6565029c7710dedf3b59e2c0a1bac40814ae2300c1ea65ba1d94fe6e68638674` |
| `python build_films.py --no-root-hook` | `build/films_v6_fxb3_nohook/` | 诊断用：Fn 键 FX Blue 会打开颗粒效果弹窗（325 处改动） | `7db292b88ed11260328655606f3b03309d3072a4259f358eabf529ead3bbe515` |

`--layout` 还保留了 v1、caves、icons、fxb1、fxb2 这些早期测试版本，仅供参考。

---

## 二、相比原厂 X-T2 4.41 的新增功能

以下功能均已在 X-T2 实机测试通过（v6-j，SD 卡启动和刷机两种方式）。

| 功能 | 内容 |
| --- | --- |
| **CLASSIC Neg.** | 新增胶片模拟。接入拍摄菜单、C1–C7、Q 菜单、胶片模拟包围、EXIF（FilmMode `0x800`），有自己的菜单、Q 菜单、回放和取景图标（字母 N/C） |
| **NOSTALGIC Neg.** | 新增胶片模拟，接入范围同上，EXIF FilmMode `0xA00`，图标字母 N/N |
| **彩色FX蓝色（Color Chrome FX Blue）** | 关 / 弱 / 强。位于“图像质量设置”菜单，可以保存到 C1–C7 |
| **Fn 键：彩色FX蓝色** | 在 Fn 键功能列表里选“彩色FX蓝色”（替换原来的“播放”项），按下后弹出和颗粒效果一样的设置窗口，可以一边看取景一边调。物理播放键不受影响 |

两款新胶片的名称是英文，说明文字是中文。

### 已知限制

- Fn 功能列表里“彩色FX蓝色”这一项暂时还用原来“播放”的图标。
- Q 菜单里没有 FX Blue。
- “保存当前设置到 C1–C7”的行为和原厂一样，没有改。
- 刷机包（方式 B）只在作者的一台 X-T2 上实机刷写过；用官方 4.41 DAT 刷回原厂没有单独实机验证。

### 版本说明

- **v6-j（当前正式版）：** 修复 v6-i 刷机后冷启动“时好时坏、黑屏”的问题。开机恢复设置时会用到的 FX Blue 代码和表全部挪进第 5 段，详见 [KEY_FINDINGS 2.2](docs/KEY_FINDINGS.md)。
- **v6-i：** SD 卡启动正常，但刷进机身后冷启动会黑屏。**不要再用 v6-i 生成的刷机包**（sha256 `43e81899…41f2`）。

---

## 三、色彩来源说明

| 项目 | 来源 |
| --- | --- |
| CLASSIC Neg. 曲线与 3×3 矩阵 | X-H1 Ultimate 配置中的 NC（`curves_rgb` + `matrix_q10`），构建时从 `inputs/xh1_ultimate_config.json` 读取 |
| NOSTALGIC Neg. 曲线与 3×3 矩阵 | X-H1 Ultimate 配置中的 NN |
| 新胶片的底层处理路径 | CLASSIC Neg. 基于原厂 CLASSIC CHROME，NOSTALGIC Neg. 基于原厂 PRO Neg. Std |
| 彩色FX蓝色 弱 / 强 | 色彩增量见 `tools/fx_blue.py`（强 = 2 × 弱） |

X-T2 没有原厂的 CLASSIC Neg. / NOSTALGIC Neg.，这里的效果是在 X-T2 的处理管线上复现的，和新机型的原厂效果不会完全一样。

---

## 四、上机使用

### 方式 A（强烈推荐）：SD 卡启动，不刷机

1. 用官方 **FUJIFILM X Acquire** 等工具备份机身设置。
2. 准备一张 **MBR + FAT32** 格式的 SD 卡，插在**卡槽 1**（卡槽 2 留空），根目录不要放其他固件或引导文件。
3. 把 `build/films_v6_fxb3/` 里的 `ffsys.bin` 和 `ffboot.bin` 复制到卡根目录（不要改名），复制后核对 SHA-256。
4. 相机关机，插卡，拔掉 USB 线。**按住“后指令拨盘（按下）+ Fn1”，同时把电源拨到 ON**。
5. SD 卡启动大约需要 **30 秒**才进入取景画面；如果秒开机，说明没有进入 SD 卡启动，运行的仍是原厂固件。
6. 打开 **MENU → 图像质量设置 → 胶片模拟**，应能看到 CLASSIC Neg. 和 NOSTALGIC Neg.；同一菜单里有“彩色FX蓝色”。

**恢复原厂：** 先把胶片模拟设回原厂胶片（如 PROVIA）、彩色FX蓝色设为关，然后正常关机，拔卡，再开机即回到原厂固件。如果死机，直接取出电池和卡即可。

### 方式 B（⚠️ 高风险）：正式刷写机身固件

> ⚠️ **刷机会改写相机内部闪存。如果固件有问题，相机可能无法开机，SD 卡启动也可能救不回来。v6-j 刷机包只在作者的一台 X-T2 上实机刷写测试过。** 只有在方式 A 已经长时间正常使用、并且你完全接受变砖风险时才考虑。
>
> **SD 卡启动正常 ≠ 刷机后正常。** 两种方式加载固件的方式不同（见 [KEY_FINDINGS 2.2](docs/KEY_FINDINGS.md)）。如果你自己改了代码，刷机前务必检查第 5 段有没有新指向第 6、7 段的引用。

**1. 生成刷机包**（在仓库根目录运行，约 30 秒）：

```bash
# 先预演：只做全部检查，不写任何文件
python tools/make_dat.py

# 确认风险后正式生成，并锁定预期哈希
python tools/make_dat.py --i-understand-this-can-brick-my-camera \
    --expect-sha256 472d1434f4bf92d2882a51b035ef9373047b7daac4e5e069a3f09aee7b69d30c
```

输出：`build/films_v6_fxb3_dat/FWUP0010.DAT`（53,543,964 B，SHA-256 `472d1434f4bf92d2882a51b035ef9373047b7daac4e5e069a3f09aee7b69d30c`，校验和 0x18252FA2），以及记录校验信息的 `dat_manifest.json`。

`make_dat.py` 默认读取 `build/films_v6_fxb3/ffboot.bin`，也就是方式 A 用的同一份镜像。它依次做这些检查，任何一步不通过都拒绝输出：

1. **自检：** 用原厂映像零改动地重建 DAT，必须和官方 `FWUP0010.DAT` 逐字节一致。压缩器、布局、校验算法都由这一步证明。
2. **改动范围：** 还原 FujiMod 的 SD 卡预加载补丁后和原厂比对，所有改动都必须落在固件分区范围内。
3. **重新打包：** 第 5、6 段用 `tools/fflz.py` 重新压缩，再重算 0x20C 的主校验。版本号保持 4.41。
4. **回读：** 用另一个独立的解码器解开新 DAT，每个分区都必须和输入镜像一致。

**2. 刷写**（富士官方的固件更新流程）：

1. 电池充满，用官方工具备份机身设置；另外准备一张卡，放好**官方原厂 4.41 `FWUP0010.DAT`** 作为恢复手段。
2. 把生成的 `FWUP0010.DAT` 复制到干净的 SD 卡根目录，插在**卡槽 1**。**不要改名**，卡上不要有其他 `.DAT`、`ffboot.bin`、`ffsys.bin`。复制后再核对一次 SHA-256。
3. **按住 DISP/BACK 键，同时把电源拨到 ON**，进入固件更新界面，按屏幕提示确认。
4. 写入过程中**绝对不要关机、取电池、拔卡或按任何键**，等相机提示完成并重新启动。
5. 刷完后做一次冷启动测试：关机、取下电池等 5 分钟以上再开机，反复几次，确认每次都能正常开机。

**同版本刷写：** 机身升级程序按“目标版本 ≥ 当前版本”判断，所以 4.41 机身可以刷这份 4.41 刷机包（已实机验证），之后也可以用官方 4.41 DAT 按同样流程刷回原厂（同一个版本判断，静态分析得出，没有单独实机验证）。

---

## 五、文档

- [docs/KEY_FINDINGS.md](docs/KEY_FINDINGS.md)：关键线索，包括地址、数据结构、空区、踩过的坑，每条标了置信度。
- [docs/notes/](docs/notes/)：逆向笔记和当前版本的测试卡。
- [docs/history/](docs/history/)：早期版本的测试卡。

---

## 六、致谢与第三方组件

| 组件 | 来源 | 许可证 |
| --- | --- | --- |
| `third_party/xt3_cfw/tools/`（GVFF 矢量图标生成） | [johnborillo/xt3-cfw](https://github.com/johnborillo/xt3-cfw)（commit 1ac5136） | MIT（`third_party/xt3_cfw/LICENSE`） |
| `third_party/xt3_cfw/fonts/Lato-Bold.ttf`（图标字母） | Lato，作者 Łukasz Dziedzic | SIL OFL 1.1（`OFL.txt`） |
| `third_party/fujimod/xt2-441.recipe.json`（配方摘录） | FujiMod | GPL-2.0（`third_party/fujimod/LICENSE`） |
| NC / NN 曲线与矩阵 | [cescqh-cloud/xh1_ultimate](https://github.com/cescqh-cloud/xh1_ultimate) | 无许可证文件，不随本仓库分发 |
| `tools/fflz.py`（FFLZ 压缩器，按 Go 源码移植为 Python） | [tiredboffin/fffw](https://github.com/tiredboffin/fffw) | MIT（`third_party/fffw_LICENSE.md`） |

## 许可证

`tools/` 下的代码以 [GPL-2.0](LICENSE) 发布。`third_party/` 下的文件各自沿用原许可证。
