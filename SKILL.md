---
name: shikaka-diary-calendar-editor
description: 生成 NOSH 风格食物日记竖版长卡片（默认），或给食卡卡月历截图添加食物贴纸；支持可配置的圆点虚线/虚线贴纸描边、kcal 标签和中文菜名。
whenToUse: 当用户要求生成食物日记长卡片、小吃家日记、小红书食物日记图、NOSH 风格日记，或给食卡卡月历截图添加食物贴纸时使用。
---

# Shikaka 食物日记 / 月历编辑器

## 0. 先判断模式（最高优先级）

| 用户意图 | 使用模式 | 输出 |
|---|---|---|
| 食物日记图、小吃家日记、小红书食物日记长卡片、NOSH 风卡片 | **DIARY / NOSH 长卡片（默认）** | 独立竖版长卡片，不是 App 截图 |
| 给食卡卡月历/月报截图加食物贴纸 | **CALENDAR / 月历截图** | 保持原截图，只叠加小贴纸 |
| 旧版 Diary App 截图叠加 | **已废弃，不要使用** | — |

**旧版 Diary 截图叠加模式已经废弃。** 用户所说的“第一张图”（App 日记输入框里平铺圆形食物 emoji 贴纸、彩色渐变背景、情绪表情模块）是反面示例，禁止继续沿用。

**用户所说的“第二张 nosh 日记卡片”已保存为 `references/nosh_diary_card_reference.png`，它是 DIARY 模式唯一的主参考样例。** 必须实际读取这张参考图后再生成；不要凭记忆猜版式。

**从本版本开始，所有食物日记图优先使用 NOSH 模板。** 除非用户明确要求其他版式，否则不要回到旧版 App 截图内贴纸的做法。

---

## 1. NOSH 食物日记长卡片（DIARY，默认）

### 1.1 主参考

- 唯一正向版式主参考：`references/nosh_diary_card_reference.png`。
- 这张参考规定：背景、页头、两列错落布局、左侧圆点、贴纸描边、kcal 标签、菜名位置和整体气质。
- 参考里的食物种类、菜名和 kcal 只是样例，不要直接抄到用户的新卡片里，除非用户明确提供了同样的数据。
- 不要再引用、复制或模仿已删除的旧版 Diary 截图叠加参考。

### 1.2 版式规则（必须遵守）

1. **整体背景**：浅米白（参考约 `#F8F4EB`）、带淡淡纸张肌理；简约手账风。不要彩色渐变背景，不要 App UI 背景。
2. **页头**：
   - 左上方：日期 + “热量”，下一行大字显示“当前总热量 / 目标热量 kcal”。
   - 右上方：小字标签“小吃家日记”；参考卡片还有 `nosh` 品牌小字，可一起保留。
3. **每一个食物是独立贴纸卡片**：
   - 食物照片放在上方；
   - 照片外围是**不规则波浪虚线（圆点虚线）描边贴纸效果**，不是简单纯色圆角框；
   - 浅色贴纸底、轻微阴影，像手账贴纸撕边；
   - 照片右上角悬浮浅色圆角标签，标注 `xxx kcal`；
   - 贴纸下方居中放食物中文名称（例如：水煮蛋、鸡腿青菜鸡蛋饭）。
4. **布局**：纵向两列排布；左侧一列小圆点；食物卡片错落摆放；留白充足、干净治愈。
5. **禁止**：做成旧版第一张图那种在输入框/App 截图里平铺圆形食物 emoji 贴纸的 UI；不要渐变彩色背景；不要情绪表情模块。
6. **字体**：圆润温柔的无衬线手写感字体；颜色低饱和深棕；不要粗黑体。默认字体为 `fonts/Yozai-Medium.ttf`。
7. **输出**：竖版长卡片，默认 `1080 × 1707`（宽度 1080，最小高度 1707；食物多时可自动加长），适合小红书/日记分享。PNG 输出。

### 1.3 文字与数据

- 日期、当前总热量、目标热量、食物名称、每个食物的 kcal 必须来自用户提供的数据或原始记录。
- 缺少名称或热量时先向用户确认；不要编造热量、品牌或菜名。
- 页头默认格式：`{日期} 热量` + `{总热量} / {目标热量} kcal`。
- 右上角标签默认：`小吃家日记`；`nosh` 小字可用 `brand.show` 隐藏。
- kcal 标签默认格式为 `{kcal}kcal`（参考卡片写法）。如果用户明确要求空格写法，把 `config/nosh_style.json` 的 `kcal_tag.format` 改为 `{kcal} kcal`。
- 食物名称要逐字保留用户给的写法，不要自动翻译或缩写。
- 左侧圆点默认是空的小圆点，与参考一致；如用户要求“小圆点序号”，把 `layout.show_dot_numbers` 设为 `true`。

### 1.4 推荐生产流程：生图模型做食物抠图 + canvas 渲染卡片

这是默认、最稳的流程。**食物照片由当前可用的生图/改图模型生成；卡片排版、文字、描边、标签由脚本确定性渲染。** 不要用脚本生成食物照片来替代生图模型。

1. **读取参考**：实际读取 `references/nosh_diary_card_reference.png`。
2. **准备食物抠图**：每个食物一张透明底 PNG（或纯色底、方便自动抠图的 PNG），主体完整，不要自带白色贴纸边框、文字或标签。生图提示词见 §1.6。
3. **写 manifest JSON**：列出日期、总热量、目标热量和每个食物的 `image / name / kcal`。格式见 §1.5。
4. **运行渲染器**：

   ```bash
   python3 scripts/render_nosh_card.py \
     --manifest input/nosh_menu.json \
     --output output/diary/nosh_2026-12-23.png
   ```

   也可以直接跑示例：

   ```bash
   python3 scripts/render_nosh_card.py \
     --manifest examples/nosh_menu_example.json \
     --output output/diary/nosh_example.png
   ```

5. **按需调整描边**：改 `config/nosh_style.json`，或用命令行参数（见 §1.7）。
6. **QA**：对照 §1.9 检查后再交付。

### 1.5 Manifest 格式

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

- `image` 相对 manifest 文件所在目录解析；也支持绝对路径。
- 食物按 manifest 顺序从左列、右列交替排布；每个食物可以用 `"column": "left"` 或 `"column": "right"` 明确指定列。
- 每个食物还可以带 `"y_offset"` 做微调（可选，非必需）。
- JPEG/PNG 都可以；透明 PNG 效果最好。纯色底图片可通过 `auto_cutout` 自动抠图。

### 1.6 食物照片生图提示词（生成抠图素材时使用）

```text
生成一个独立的食物照片抠图素材，用于 NOSH 食物日记长卡片：
- 主体：{食物名称}，真实普通手机随手拍，放在普通餐盘/碗/杯子/外卖盒/包装里；可保留手部、餐具、包装，但必须是一个完整、可独立使用的抠图主体。
- 背景：纯色干净背景（优先纯洋红 #FF00FF 或纯绿 #00FF00，方便自动抠图），主体完整，四周留出安全边距；背景不要有投影，不要其他道具。
- 质感：自然室内光、稍微不完美的曝光、真实纹理、日常份量；参考 references/nosh_diary_card_reference.png 里食物照片的真实感，但不要参考它的卡片排版。
- 不要：文字、数字、标签、水印、额外 logo、白色贴纸边框、日历/界面/卡片/emoji；贴纸描边、kcal 标签、菜名由渲染器统一添加。
- 输出：单张图，主体居中，背景颜色均匀，方便抠图。如模型支持透明背景，直接输出透明底 PNG。
```

- 优先使用用户提供的真实食物照片。
- 如果用户给的是 App 日记截图，不要把它当输出画布；从截图里读取日期、总热量和食物数据，再按 NOSH 模板生成新卡片。截图里读不到的字段要问用户，不要编造。

### 1.7 描边配置（可切换虚线粗细、圆点大小）

默认配置在 `config/nosh_style.json`。常用参数：

| 参数 | 作用 | 默认 |
|---|---|---|
| `sticker.style` | `dotted` 圆点 / `dashed` 虚线 | `dotted` |
| `sticker.dot_size` | 圆点直径（px） | `6` |
| `sticker.dot_gap` | 圆点中心间距（px） | `12` |
| `sticker.dash_width` | 虚线粗细（px，dashed 模式） | `4` |
| `sticker.dash_length` | 每段虚线长度（px） | `14` |
| `sticker.dash_gap` | 虚线间隔（px） | `10` |
| `sticker.border_pad` | 白色贴纸底边宽度（px） | `12` |
| `sticker.outline_offset` | 虚线/圆点距离白边（px） | `5` |
| `sticker.wobble_amplitude` | 波浪起伏幅度（px） | `2.5` |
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

# 切换成虚线描边，并改粗细
python3 scripts/render_nosh_card.py --manifest input/nosh_menu.json \
  --output output/diary/nosh_2026-12-23.png \
  --outline-style dashed --dash-width 5 --dash-length 16 --dash-gap 12
```

### 1.8 如果必须用生图模型一次生成整张卡片（兜底）

只有在无法运行 canvas 渲染器，或用户明确要求“直接生成整张图”时才使用。必须把 `references/nosh_diary_card_reference.png` 作为唯一正向主参考送给模型，并在提示里逐条写入版式约束；中文文字容易失真，生成后要逐字检查，通常仍建议回到 canvas 渲染器重做文字。

```text
生成一张竖版 NOSH 风格食物日记长卡片，1080×1707 或更长，严格以图1（references/nosh_diary_card_reference.png）为唯一正向主参考；不要参考任何 App 截图、圆形 emoji 贴纸、渐变彩色背景或情绪表情模块。

版式必须遵守：
- 浅米白背景，淡淡纸张肌理，简约手账风。
- 左上：{日期} 热量；下一行大字 {总热量} / {目标热量} kcal。
- 右上：小字标签“小吃家日记”（可带 nosh 品牌小字）。
- 纵向两列，左侧一列小圆点，食物卡片错落摆放，留白充足。
- 每个食物是一张 independent 贴纸卡片：食物照片在上，外围是不规则波浪圆点虚线描边（白色贴纸底、轻微阴影）；照片右上角悬浮浅色圆角 kcal 标签；照片下方居中放中文菜名。
- 字体：圆润温柔的无衬线手写感，低饱和深棕，不要粗黑体。
- 食物依次为：{food1 名称}，{kcal} kcal；{food2 名称}，{kcal} kcal；……
- 所有文字逐字准确：{日期}、{总热量}/{目标热量}、“小吃家日记”、每个菜名和 kcal。
- 禁止：App UI、输入框、圆形食物 emoji 贴纸、彩色渐变背景、情绪表情模块、水印、额外 logo、与食物无关的文字。
```

### 1.9 NOSH 卡片 QA

- [ ] 是否真的是一张独立竖版卡片，而不是 App 截图？
- [ ] 背景是浅米白纸张肌理，没有彩色渐变？
- [ ] 左上有日期 + 热量 + 总热量/目标 kcal，右上有“小吃家日记”？
- [ ] 两列排布、左侧小圆点、卡片错落、留白充足？
- [ ] 每个食物都是独立贴纸，外围是不规则波浪圆点/虚线描边，而不是纯色圆角框？
- [ ] 每个贴纸右上角有浅色圆角 kcal 标签？
- [ ] 每个贴纸下方居中放中文菜名？
- [ ] 字体圆润柔和、低饱和深棕，不是粗黑体？
- [ ] 所有菜名/kcal/日期/总热量都来自用户数据，没有编造？
- [ ] 没有旧版 App 截图、圆形 emoji 贴纸、渐变背景、情绪模块？
- [ ] 输出宽度 1080（或用户指定宽度），高度 ≥1707 或按内容加长，文字/贴纸没有裁切？

---

## 2. CALENDAR 月历截图模式

日历模式仍然使用“锁定截图”的规则：**原截图就是底图，只能叠加小贴纸，不能重绘 UI。**

- 保持原始画布尺寸、比例、裁切、字体、日期、kcal/运动数据、导航、状态栏、背景等完全不变。
- 只允许在日期格内叠加食物贴纸；不要重绘整张月历。
- 使用月历参考（见 §2.1），不要用 NOSH 卡片参考来改月历版式。
- 只给有记录的日期加贴纸；不要自动填满空白日期。
- 贴纸要小、紧凑、在日期格内、不遮挡日期/热量/运动数据，整月风格统一但有变化。
- 不要把月历格做成大海报/大插画。
- 输出到 `output/calendar/<原文件名>_sticker.png`。

### 2.1 月历参考文件

```text
references/calendar_sticker_reference_01.png
references/calendar_sticker_reference_02.png
references/calendar_sticker_reference_03.png
references/calendar_food_realism_reference_01.jpg
references/calendar_food_realism_reference_02.jpg
```

- `calendar_sticker_reference_*` 负责月历贴纸的尺寸、位置、密度和版式。
- `calendar_food_realism_reference_*` 负责食物照片的真实感，不负责月历版式。
- 这些参考都是 flat 文件，没有子目录。
- 旧版 `diary_*` 参考已删除；不要再用它们做月历或日记。

---

## 3. 食物真实感（DIARY 和 CALENDAR 通用）

食物要像普通人用手机随手拍的真实照片，而不是商业美食摄影。

- 优先：自然室内光、稍微不完美的曝光、真实纹理、普通餐盘/碗/杯子/外卖盒/包装、日常份量、自然阴影；手拿食物、餐具、包装可以保留。
- 避免：影棚布光、商业广告、图库美食、3D 渲染、插画、塑料感、过度锐化、过度饱和、完美对称摆盘、夸张蒸汽、漂浮食物。
- 不确定时，选择更日常、更随意、更像手机照片的效果。
- NOSH 卡片里，食物照片本身不要带文字、logo（包装原有除外）、白色贴纸边框；描边、kcal 标签、菜名由渲染器统一加。

---

## 4. 禁止事项

除非用户明确要求，否则不要：

- 把 NOSH 日记卡片做成 App 截图/输入框 UI；
- 使用旧版第一张图那种圆形食物 emoji 贴纸平铺；
- 使用彩色渐变背景或情绪表情模块；
- 把食物贴纸平铺到 App 日记页面上冒充 NOSH 卡片；
- 修改月历截图的任何 UI 像素、日期、热量/运动数字；
- 编造食物名称、热量、日期、目标热量；
- 把 NOSH 参考里的食物/文字直接抄进用户的新卡片；
- 使用已删除的旧版 Diary 截图叠加参考；
- 添加水印、无关 logo、广告语、假 UI。

---

## 5. 文件与命令

```text
references/nosh_diary_card_reference.png    # DIARY 唯一主参考
references/calendar_*                       # CALENDAR 参考
config/nosh_style.json                      # 纸张/字体/布局/描边/标签参数
scripts/render_nosh_card.py                 # NOSH canvas 渲染器
requirements.txt                            # Python 依赖（Pillow / numpy）
fonts/Yozai-Medium.ttf                      # 默认中文圆润手写感字体（OFL）
fonts/OFL.txt                               # 字体许可
examples/nosh_menu_example.json             # manifest 示例
examples/foods/                             # 示例食物抠图
examples/nosh_card_example.png              # 渲染示例
output/diary/                               # 日记卡片输出
output/calendar/                            # 月历输出
```

- 渲染器需要 Python 3、Pillow、numpy。
- 示例命令见 §1.4。
- 修改描边参数见 §1.7。
- 旧版 Diary 截图参考已删除，不再保留。

---

## 6. 输出规则

- NOSH 日记卡片：`output/diary/nosh_<日期>.png`；日期建议 `YYYY-MM-DD`。
- 月历：`output/calendar/<原文件名>_sticker.png`。
- 不要覆盖用户原始文件。
- 交付前按 §1.9 或月历规则做 QA。
