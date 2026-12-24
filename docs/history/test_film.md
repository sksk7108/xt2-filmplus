# TEST 胶片骨架：第一张上机验证卡（v2）

目标：只验证“菜单能多出一行、选中后成像走原厂管线”，不做新颜色、不改 flash。
输出在 `out_test/`：`ffboot.bin`（46,505,984 B）+ `ffsys.bin`（2,048 B）。

v2 修复了两处 v1 的问题：

1. v1 的新表放在 0xFB0400，但 section-5 实际结束于 **0xFB035C**，新表落在未加载的
   gap 里。v2 改放到 section-6 尾部 **0x1AA90C0 / 0x1AA9500 / 0x1AA9940**。
2. X-T2 有 **三份**相同的胶片子菜单 val/disp 表；v1 只补了第一份。v2 三份全补，
   对应描述符 0xEE5144、0xEEA330、0xEBCDF8、0xEDB9F4。

## 改了什么

| 地址 | 内容 | 旧值 → 新值 |
| --- | --- | --- |
| 0x00E8BBB4 + 2*16 | ConvTable 第 2 行 | `(2, 0x7FFFFFFE, 2, 0x7FFFFFFE)` → `(1, 2, 1, 3)`（复制 VELVIA 行） |
| 0x1AA90C0 / 0x1AA9500 / 0x1AA9940 | 三份新 val 表 | 在 UI 1 后插入 `{2,0}` |
| 0x1AA9200 / 0x1AA9640 / 0x1AA9A80 | 三份新 disp 表 | 在 index 3 插入该上下文的 VELVIA disp 行 |
| 四个描述符 +0x14/+0x18 | val/disp 指针 | 改到上面的新表 |

含义：隐藏 UI 值 **2** 被映射到 **VELVIA**，并插入到“VELVIA（UI 1）”之后。
菜单里会出现**连续两个 VELVIA**。选中第二个时 NVRAM 存 1（VELVIA），成像走原厂
VELVIA 管线。这是纯 plumbing 测试，比“第二个 PROVIA”更容易确认。

## 上机步骤

1. 用 **FAT32/MBR** 测试卡，把 `out_test/ffsys.bin` 和 `out_test/ffboot.bin`
   复制到卡根目录。覆盖旧文件后重新核对 SHA-256：
   `ffboot.bin cdf78cd344166dbc87a983c691c4367196f8a3faf4d9af1eba508ed7126e376c`。
2. 相机关机，插卡，**按住 Fn1 + 按下后指令拨盘**，电源拨到 ON。
3. 先确认**确实是从卡启动**：原厂开机几乎是瞬间，SD 启动约 30 秒。
   如果秒开机，说明没进 SD 启动，菜单当然还是原厂。
4. 约 30 秒进画面后，打开 **MENU → 图像质量设置 → 胶片模拟**，
   在 **VELVIA** 之后应看到**第二个 VELVIA**。
5. 选中第二个 VELVIA，拍一张 JPEG，确认取景/直出与 VELVIA 一致。
6. 测完设回原厂胶片，正常关机拔卡，再开机回原厂。

**不要刷机；保留原厂恢复卡。**

## 实测结果（2026-12-10）

v2 上机：胶片菜单出现

```
STD   VELVIA   ASTIA   VELVIA
UI0   UI3      UI1     UI2(新插入)
```

三链（ConvTable → val/disp → 描述符）生效。但选中第二个 VELVIA 会自动跳回
ASTIA，预览也是 ASTIA。

原因：v2 复制的是 **ConvTable row1（UI 1 = ASTIA，mode 1）**，而 Velvia 是
**UI 3（mode 3）**。新行显示 VELVIA，实际模式却是 ASTIA，相机刷新后回到
ASTIA 行。

v3 修正：ConvTable row2 复制 **row3（`(3,1,3,2)`，mode 3 = VELVIA）**。
新镜像 SHA-256：
`7437ab8bc1f3898c7d6b1da95e6c45efaf55c1e8752342b9fd8332a90e18ee2b`。

UI 值映射（X-T2 菜单）：

| UI 值 | 显示 | ConvTable mode |
| ---: | --- | ---: |
| 0 | STD / PROVIA | 0 |
| 1 | ASTIA | 1 |
| 2 | 隐藏（测试用） | 2（原厂） |
| 3 | VELVIA | 3 |

## 如果仍然没有第二行

按顺序排查：

1. **是否真的从卡启动**：开机是否约 30 秒？卡根目录是否是 `ffsys.bin` + `ffboot.bin`？
   按键是否是 Fn1 + 后拨盘按下？
2. **卡上的文件是否是新版**：核对 SHA-256；重新复制，避免相机/读卡器缓存。
3. **菜单上下文**：Still Main、Q 菜单、列表视图可能各用一份表；v2 已三份全补。
   如果 Still Main 仍无，换 Q 菜单看是否出现两个 VELVIA。
4. **UI 值上限**：如果三处都没有，说明 UI 框架对胶片值 2 有额外合法性检查或
   不使用这些 val 表；下一步需要找 `cmp #0x11` 附近的检查点或 UI 值列表。
5. **空洞不可写**：如果开机黑屏/死机，section-6 尾部可能不可写；换到别的已映射
   空洞，并保留原厂恢复卡。

## 之后的真实新胶片

TEST 通过后，把 UI 值 2 的 ConvTable 行改成新 `bkup_id`（如 22）、新 `mode_id`，
并在 CapTable（0xE7BCCC）追加对应 mode 行；然后把曲线/矩阵接到
`0x15703F8` / `0x1570668` / `0x156D348` / `0x156FCEC`。名称/图标再走文本链路
（MSG_EXT + 语言包或查找钩子）。
