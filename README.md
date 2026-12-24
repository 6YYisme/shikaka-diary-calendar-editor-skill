# 食卡卡 · NOSH 食物日记长卡片 / 月历贴纸

本仓库现在默认生成 **NOSH 风格的食物日记竖版长卡片**，同时保留给食卡卡月历/月报截图添加小食物贴纸的能力。

> **主参考**：用户提供的 NOSH 日记卡片已保存为 [`references/nosh_diary_card_reference.png`](references/nosh_diary_card_reference.png)，是 Diary 模式的唯一正向版式主参考。
>
> **旧版废弃**：旧版 Diary 截图叠加（App 输入框里平铺圆形食物 emoji 贴纸、彩色渐变背景、情绪表情模块）已废弃，旧版 `diary_*` 参考已删除，不再沿用。

![NOSH 日记卡片示例](examples/nosh_card_example.png)

示例使用 `examples/nosh_menu_example.json` 和 `examples/foods/` 里的示例食物抠图渲染，仅用于演示模板；实际使用时替换成用户的日期、食物名称、kcal 和食物照片。

---

## 1. 新模板固定规则

1. **背景**：浅米白、淡淡的纸张肌理，简约手账风；不要彩色渐变背景。
2. **页头**：左上日期 + “热量”，下一行大字显示当前总热量 / 目标热量 kcal；右上角小字标签“小吃家日记”（可带 `nosh` 小字）。
3. **每个食物是一张独立贴纸卡片**：
   - 食物照片在上；
   - 照片外围是不规则波浪虚线（圆点虚线）描边，白色贴纸底 + 轻微阴影，像手账贴纸撕边；
   - 照片右上角悬浮浅色圆角标签，标注 `xxx kcal`；
   - 贴纸下方居中放食物中文名称，例如：水煮蛋、鸡腿青菜鸡蛋饭。
4. **布局**：纵向两列；左侧一列小圆点；卡片错落摆放，留白充足。
5. **禁止**：旧版第一张图的 App 截图/输入框 UI、圆形食物 emoji 贴纸、渐变彩色背景、情绪表情模块。
6. **字体**：圆润温柔的无衬线手写感字体，低饱和深棕，不要粗黑体。默认使用随仓库附带的 `fonts/Yozai-Medium.ttf`（OFL 许可）。
7. **输出**：竖版长卡片，默认 `1080 × 1707`，宽度 1080、最小高度 1707；食物多时自动加长，适合小红书/日记分享。

---

## 2. 快速开始

### 2.1 环境

- Python 3
- Pillow
- numpy

DSH 自带的 Python 已包含这两个库；其他环境可执行 `pip install -r requirements.txt`。也可以直接用系统 Python，只要 `import PIL` 和 `import numpy` 正常。

### 2.2 运行示例

在本仓库根目录执行：

```bash
python3 scripts/render_nosh_card.py \
  --manifest examples/nosh_menu_example.json \
  --output output/diary/nosh_example.png
```

生成结果会保存为 `output/diary/nosh_example.png`。示例不依赖网络。

### 2.3 生成自己的卡片

1. 准备食物抠图：每个食物一张透明底 PNG（或纯色底、可自动抠图的 PNG）。
2. 写 manifest（见 §3）。
3. 运行：

```bash
python3 scripts/render_nosh_card.py \
  --manifest input/nosh_menu.json \
  --output output/diary/nosh_2026-12-23.png
```

---

## 3. Manifest 格式

```json
{
  "date": "2026-12-23",
  "total_kcal": 1497,
  "target_kcal": 1500,
  "label": "小吃家日记",
  "brand": "nosh",
  "foods": [
    {"image": "foods/egg.png", "name": "水煮蛋", "kcal": 71},
    {"image": "foods/milk.png", "name": "伊利纯牛奶", "kcal": 162},
    {"image": "foods/banana.png", "name": "香蕉", "kcal": 104},
    {"image": "foods/rice.png", "name": "鸡腿青菜鸡蛋饭", "kcal": 560},
    {"image": "foods/soup.png", "name": "紫菜海鲜菇鸡蛋汤", "kcal": 180},
    {"image": "foods/tea.png", "name": "QQ美莓奶茶", "kcal": 420}
  ]
}
```

- `image` 相对 manifest 文件所在目录解析，也支持绝对路径。
- 不写 `column` 时按 manifest 顺序左、右、左、右交替排布；要指定列可写 `"column": "left"` / `"column": "right"`。
- 支持 `y_offset` 做垂直微调。
- 日期、总热量、目标热量、食物名称、kcal 必须来自用户数据或原始记录；缺少时先问用户，不要编造。
- 如果输入是食卡卡日记截图，不要把它当输出画布；从截图提取日期/总热量/食物数据，再生成新的 NOSH 卡片。截图里没有的字段要问用户。

---

## 4. 食物抠图怎么准备

用当前可用的生图/改图模型生成食物照片，再由 canvas 渲染器统一加贴纸描边、kcal 标签和菜名。**不要用脚本生成食物照片来替代生图模型。**

生图提示词模板见 [`SKILL.md` §1.6](SKILL.md)。

要点：

- 独立食物主体，普通手机随手拍质感；
- 纯色干净背景（优先纯洋红 `#FF00FF` 或纯绿 `#00FF00`）或透明底；
- 主体完整、四周留边距；
- 不要文字、数字、水印、白色贴纸边框、App UI、卡片排版；
- 手部、餐具、包装可以保留，但必须能作为一个独立抠图主体使用。

渲染器默认会尝试对透明通道不明显的图片自动抠纯色背景；复杂背景的图片请先做好透明底 PNG。

---

## 5. 描边参数（可切换虚线粗细、圆点大小）

配置文件：[`config/nosh_style.json`](config/nosh_style.json)。

| 参数 | 作用 | 默认 |
|---|---|---|
| `sticker.style` | `dotted` 圆点 / `dashed` 虚线 | `dotted` |
| `sticker.dot_size` | 圆点直径（px） | `6` |
| `sticker.dot_gap` | 圆点中心间距（px） | `12` |
| `sticker.dash_width` | 虚线粗细（px，dashed 模式） | `4` |
| `sticker.dash_length` | 每段虚线长度（px） | `14` |
| `sticker.dash_gap` | 虚线间隔（px） | `10` |
| `sticker.border_pad` | 白色贴纸底边宽度（px） | `12` |
| `sticker.outline_offset` | 虚线/圆点到白边的距离（px） | `5` |
| `sticker.wobble_amplitude` | 波浪幅度（px） | `2.5` |
| `sticker.wobble_wavelength` | 波浪波长（px） | `90` |
| `layout.column_width` | 单列最大宽度（px） | `380` |
| `layout.max_sticker_height` | 单张贴纸最大高度（px） | `350` |
| `layout.show_dot_numbers` | 左侧圆点是否显示序号 | `false` |

命令行覆盖示例：

```bash
# 圆点更大、间距更宽
python3 scripts/render_nosh_card.py --manifest input/nosh_menu.json \
  --output output/diary/nosh_2026-12-23.png \
  --dot-size 7 --dot-gap 14

# 改成虚线描边，调整虚线粗细
python3 scripts/render_nosh_card.py --manifest input/nosh_menu.json \
  --output output/diary/nosh_2026-12-23.png \
  --outline-style dashed --dash-width 5 --dash-length 16 --dash-gap 12
```

其他常用参数：`--border-pad`、`--outline-offset`、`--wobble-amplitude`、`--wobble-wavelength`、`--font`、`--width`、`--height`、`--style`。

### 常用开关

- 想按文字规则写成 `71 kcal`（带空格）：把 `config/nosh_style.json` 的 `kcal_tag.format` 改为 `"{kcal} kcal"`。
- 想让左侧圆点显示序号：把 `layout.show_dot_numbers` 改为 `true`。
- 想隐藏右上角 `nosh` 小字：把 `brand.show` 改为 `false`。
- 想换字体：改 `font.path`，或用 `--font /path/to/font.ttf`。

---

## 6. 月历截图模式

月历模式仍然是“锁定截图”：原截图就是底图，只能叠加小食物贴纸。

规则摘要：

- 保持原画布尺寸、比例、UI、日期、kcal/运动数据、导航、状态栏不变。
- 只给有记录的日期加小贴纸，不自动填满空白日期。
- 贴纸要小、在日期格内、不遮挡日期/热量/运动数据。
- 使用 `references/calendar_sticker_reference_*.png` 参考版式与贴纸大小；
  `references/calendar_food_realism_reference_*.jpg` 只参考食物真实感，不参考版式。
- 输出到 `output/calendar/<原文件名>_sticker.png`。
- 不要把 NOSH 长卡片模板套到月历截图上，也不要用月历参考来改 NOSH 卡片。

---

## 7. 目录结构

```text
.
├── SKILL.md
├── README.md
├── config/
│   └── nosh_style.json
├── references/
│   ├── nosh_diary_card_reference.png
│   ├── calendar_sticker_reference_01.png
│   ├── calendar_sticker_reference_02.png
│   ├── calendar_sticker_reference_03.png
│   ├── calendar_food_realism_reference_01.jpg
│   └── calendar_food_realism_reference_02.jpg
├── scripts/
│   └── render_nosh_card.py
├── requirements.txt
├── fonts/
│   ├── Yozai-Medium.ttf
│   └── OFL.txt
├── examples/
│   ├── nosh_menu_example.json
│   ├── foods/
│   └── nosh_card_example.png
└── output/
    ├── diary/
    └── calendar/
```

旧版 `references/diary_sticker_reference_*` 和 `references/diary_food_realism_reference_*` 已删除，不再作为参考。

---

## 8. 参考与许可

- NOSH 主参考：`references/nosh_diary_card_reference.png`（由用户提供，作为唯一正向版式主参考）。
- 月历参考：`references/calendar_sticker_reference_*`、`references/calendar_food_realism_reference_*`。
- 默认字体：Yozai（悠哉字体）Medium，OFL-1.1 许可，随仓库附带 `fonts/Yozai-Medium.ttf` 和 `fonts/OFL.txt`。字体项目：<https://github.com/lxgw/yozai-font>。
- 示例食物图片仅用于演示模板；实际生产请使用用户提供的或重新生成的对应食物图片。

---

## 9. 详细规则

完整模式选择、版式规则、生图提示词、QA 清单和月历规则见 [`SKILL.md`](SKILL.md)。
