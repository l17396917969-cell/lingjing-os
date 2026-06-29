# data_viz_screen 场景 Spec（最终版）

> **日期**: 2026-06-24 | **场景 ID**: `data_viz_screen`  
> **场景名称**: 可视化大屏 / 数据驾驶舱  
> **触发词**: "大屏" / "可视化大屏" / "驾驶舱" / "监控大屏" / "态势大屏"
> **调用示例**：`基于灵境规范，实现一个飞行态势大屏`
> **样式入口**：`lingjing-core-data-viz.css`
> **资产目录**：`assets/data-viz/`

---

## 一、框架壳（唯一结构约束）

```html
<div class="dv-screen-root">
  <!-- 全屏固定，100vw × 100vh，overflow: hidden -->
</div>
```

就这一层。内部布局自由组合，不设 DOM 链约束。

---

## 二、设计 Token

```
间距系:
  --dv-screen-padding: 20px       # 屏幕边缘内边距
  --dv-card-gap: 10px             # 卡片间间距

文字系:
  --dv-text-system-name: 32px     # 顶部系统名称
  --dv-text-title: 18px           # 卡片标题
  --dv-text-value: 24px           # 核心指标数值
  --dv-text-label: 13px           # 指标标签
  --dv-text-body: 14px            # 正文

卡片视觉系:
  --dv-card-border: 1px solid rgba(8, 142, 198, 0.30)
  --dv-card-bg: linear-gradient(180deg, rgba(2, 98, 179, 0.20), rgba(5, 89, 149, 0.70))
  --dv-card-blur: 10px
  --dv-corner-color: #1890ff
  --dv-corner-size: 10px
```

所有 HTML 中禁止硬编码颜色/间距/字号。必须引用 `--dv-*` Token。

---

## 三、组件体系

### dv-topbar（顶部栏）

```
dv-topbar
├── dv-topbar__bg              ← 切图背景（assets/data-viz/dv-topbar-bg.png）
├── dv-topbar__title           ← 系统名称（--dv-text-system-name，居中）
└── dv-topbar__time            ← 时间显示（右侧，自动更新）
```

### dv-card（卡片容器）

```html
<!-- dv-card 自身约束 -->
<!--   最小宽度: 280px               -->
<!--   最小高度: 200px               -->
<!--   不适合极宽极矮的内容条        -->
```

```
dv-card
├── dv-card-title              ← 卡片标题栏（切图背景）
│   ├── dv-card-title__icon    ← apng 图标（从 icon-semantic-map 自动匹配）
│   └── dv-card-title__text    ← 标题文字
└── dv-card-body               ← 毛玻璃内容区
```

**dv-card 修饰符**

| 修饰符 | 作用 |
|--------|------|
| `dv-card--primary` | 主图卡：在同栏内占双倍弹性空间（flex:2），突出中央主视觉 |

**dv-card-title 变体（二选一）**

| 变体 | 切图来源 | 适用场景 |
|------|----------|----------|
| 默认（无修饰符）| `panel-header-small.png` + 扫光动效 | overlay 地图浮层、指挥中心人格 |
| `dv-card-title--plain` | 同款切图，无扫光动效 | 三栏运营看板、分析师/管理层人格 |

> 中栏（`dv-panel--center`）内的 `dv-card-title--plain` 自动升大切图（`panel-header-large.png`），高度保持 40px 不变，无需额外修饰符。

---

### dv-card-body 内容区组件

#### dv-stat-row（主图卡顶部指标行）

主图卡顶部横排 4 格等宽指标，flex-shrink:0，有底部分隔线。仅在 `dv-card--primary` 内使用。

```html
<div class="dv-stat-row">
  <div class="dv-stat">
    <span class="dv-stat__value">3,842</span>
    <span class="dv-stat__label">累计架次</span>
  </div>
  <!-- × 4 -->
</div>
```

`dv-stat__value` 修饰符：`--success` / `--warning` / `--danger`（仅在数据有语义时用，不滥用）

#### dv-metric-grid（KPI 大图标指标卡组）

2×2 网格，每格含 64px 图标底座 + 数值 + 环比箭头。

```html
<div class="dv-metric-grid">
  <div class="dv-metric">
    <span class="dv-metric__icon-wrap">
      <img class="dv-metric__icon" src="...图标.png" alt="">
    </span>
    <span class="dv-metric__copy">
      <span class="dv-metric__label">当日架次</span>
      <span class="dv-metric__value">128</span>
      <span class="dv-metric__delta dv-metric__delta--up">↑ 6 较昨日</span>
    </span>
  </div>
</div>
```

`dv-metric__value` 修饰符：`--primary` / `--success` / `--warning` / `--danger`（仅异常数据用）  
`dv-metric__delta` 修饰符：`--up`（绿）/ `--down`（红）

#### dv-chart-container（图表容器）

单图表撑满父容器，flex:1。直接放在 `dv-card-body` 内。

```html
<div class="dv-chart-container" id="chartXxx"></div>
```

#### dv-chart-row（多图横排）

多个图表等分横排（如三个 gauge 并列）。

```html
<div class="dv-chart-row">
  <div class="dv-chart-container" id="chart0"></div>
  <div class="dv-chart-container" id="chart1"></div>
  <div class="dv-chart-container" id="chart2"></div>
</div>
```

#### dv-marquee（无限上滚轮播）

内容自动向上无缝循环，hover 暂停。内容必须复制两份（第二份加 `aria-hidden="true"`）。

```html
<div class="dv-marquee" style="--dv-marquee-duration:18s">
  <div class="dv-marquee__track">
    <!-- 第一份内容 -->
    <!-- 第二份内容（aria-hidden="true"） -->
  </div>
</div>
```

速度参考：5条内容用 14s，10条用 20s，进度条组用 24s。

**轮播进度条组**：用 `dv-marquee__progress-set` 包裹，自带行间距和底部留白。

**轮播表格**（固定表头 + 滚动 tbody）：

```html
<!-- 固定表头 -->
<table class="dv-table dv-table--head-only">
  <colgroup><col class="dv-col--40"><col class="dv-col--30"><col class="dv-col--30"></colgroup>
  <thead>...</thead>
</table>
<!-- 轮播 tbody -->
<div class="dv-marquee" style="--dv-marquee-duration:18s">
  <div class="dv-marquee__track">
    <table class="dv-table dv-table--body-only">...</table>
    <table class="dv-table dv-table--body-only" aria-hidden="true">...</table>
  </div>
</div>
```

列宽辅助类（代替 `col style="width:X%"`，避免 audit inline_style 警告）：

| 类名 | 宽度 |
|------|------|
| `dv-col--40` | 40% |
| `dv-col--30` | 30% |
| `dv-col--24` | 24% |
| `dv-col--18` | 18% |

#### dv-badge（状态内联标签）

| 修饰符 | 颜色语义 |
|--------|----------|
| `dv-badge--success` | 绿，已完成/正常 |
| `dv-badge--warning` | 橙，滞后/待确认 |
| `dv-badge--danger` | 红，异常/中断 |
| `dv-badge--info` | 蓝，进行中/信息 |

> 进度排行列表内不建议同时显示 badge + 进度条，二者都在表达进度状态，择一即可。

---

### dv-panel（面板容器，可选）

用于组织多栏布局时的列容器。纯布局辅助，不设视觉样式。

### 布局参考配方（compositions，非强制模板）

以下配方是推荐起步点，Claude 应优先选择最接近的配方进行适配，而不是从头猜测布局。  
审计不检查是否使用配方 —— 只检查 Token/类名/框架壳。

```
配方 A（三栏监控型）
  用途: 多指标 + 中央主图 + 右侧详情
  结构: dv-panel--left(25%) | dv-panel--center(50%) | dv-panel--right(25%)
  典型: KPI卡组 + 地图/态势图 + 列表/详情卡

配方 B（两栏主次型）
  用途: 主区大图 + 次区指标列表
  结构: dv-panel--primary(60%) | dv-panel--secondary(40%)
  典型: 大地图 + 右侧告警列表/指标卡组

配方 C（中央焦点型）
  用途: 单一中央主图，四周点缀指标卡
  结构: dv-card 散布在 dv-screen-root 四周，中央为大地图/图表
  典型: 全屏态势地图 + 角落 KPI 浮动卡

配方 D（四栏均匀型）
  用途: 四方格指标总览
  结构: dv-panel × 4（各 25%）
  典型: 多维度指标并排对比
```

**规则**：配方只作引导，不设 `layout_mode` 编号。Claude 可混合、可增减栏数、可跨越配方组合。

---

## 四、语义图标映射

### 映射表位置

`assets/data-viz/icon-semantic-map.json`

### 匹配规则（三级优先级）

```
优先级 1: dv-card-title__text 的核心名词
          直接对标题文字分词，取核心名词在 mapping 中查匹配
          例: "告警统计" → 核心名词"告警" → 报警灯.png

优先级 2: dv-card-body 内的标签文字
          若标题匹配不到（匹配数=0），扫描卡片内容区的 stat-label / badge 文字
          例: 标题"运行态势"匹配不到 → 内容区有"异常工位:3" → "异常" → 报警灯.png

优先级 3: 兜底
          以上均匹配不到 → 使用 圆形背板.png
```

**实现要求**：60 个图标全部建 mapping，每个至少 3 个中文关键词。完成后用 10 个常见大屏卡片标题跑一遍验证，确保无高频漏配。

### 映射表示例

```json
[
  {"icon": "折线图.png",   "keywords": ["趋势","走势","折线","trend","变化","波动","波动"]},
  {"icon": "饼图.png",     "keywords": ["占比","分布","比例","构成","组成","pie"]},
  {"icon": "柱状图.png",   "keywords": ["排行","对比","柱状","bar","统计","比较","对比"]},
  {"icon": "报警灯.png",   "keywords": ["告警","报警","异常","alert","危险","故障","警报"]},
  {"icon": "监控.png",     "keywords": ["监控","监测","巡视","camera","视频","摄像头"]},
  {"icon": "服务器_1.png", "keywords": ["服务器","设备","主机","server","节点","服务"]},
  {"icon": "AI.png",       "keywords": ["人工智能","ai","智能","算法","模型","推理"]},
  {"icon": "地球.png",     "keywords": ["全球","地图","世界","航线","earth","定位"]},
  {"icon": "火箭.png",     "keywords": ["发射","进度","推进","rocket","起飞","进度"]},
  {"icon": "靶子.png",     "keywords": ["目标","指标","kpi","达标","完成率","命中"]},
  {"icon": "数据库.png",   "keywords": ["数据","存储","database","仓库","数据量"]},
  {"icon": "锁.png",       "keywords": ["安全","加密","权限","lock","保密"]},
  {"icon": "消息.png",     "keywords": ["消息","通知","信息","msg","公告","推送"]},
  {"icon": "人物.png",     "keywords": ["用户","人员","员工","person","人力"]},
  {"icon": "群组.png",     "keywords": ["团队","小组","部门","group","班组"]},
  {"icon": "文件管理.png", "keywords": ["文件","文档","doc","档案","资料"]},
  {"icon": "搜索.png",     "keywords": ["搜索","查找","查询","search","检索"]},
  {"icon": "设置.png",     "keywords": ["设置","配置","system","参数","选项"]},
  {"icon": "订单.png",     "keywords": ["任务","订单","工单","task","作业","批次"]},
  {"icon": "分布式.png",   "keywords": ["分布","集群","分布式","多个","部署"]},
  {"icon": "云计算.png",   "keywords": ["云","cloud","云计算","云端"]}
]
```

**要求**：60 个图标全部建映射，每个至少 3 个关键词。

---

## 五、官方资产清单

```html
assets/data-viz/
├── icons/                          ← 60 个 apng 2.5D 动画图标
│   ├── AI.png
│   ├── 饼图.png
│   ├── 报警灯.png
│   ├── ...（全部 60 个）
│   └── 总服务器.png
├── maps/                           ← 地图 GeoJSON 资产
│   ├── china_provinces.json        ← 中国省界
│   └── world_countries.json        ← 世界国界
├── dv-topbar-bg.png                ← 顶部栏切图
├── dv-card-title-bg.png            ← 卡片标题切图（小卡）
├── dv-card-title-bg-lg.png         ← 卡片标题切图（大卡/中央卡）
├── dv-bg-scene.png                 ← 大屏整体背景
└── icon-semantic-map.json          ← 语义→图标映射表
```

Claude 执行时：将 `assets/data-viz/` 下所有资源复制到调用方项目的对应目录，HTML 中通过相对路径引用落地后的文件。

### 资产落地约定

为保持跨项目一致性，官方资产统一落到调用方项目的以下结构：

```
调用方项目/
└── assets/
    └── lingjing/
        └── data-viz/
            ├── icons/          ← 60 个 apng
            ├── dv-topbar-bg.png
            ├── dv-card-title-bg.png
            ├── dv-card-title-bg-lg.png
            ├── dv-bg-scene.png
            └── icon-semantic-map.json
```

Claude 生成 HTML 时，资源路径统一使用 `assets/lingjing/data-viz/...`。
此约定对全部 data_viz 调用方项目一致，不因项目自身结构变化。

---

## 六、图表规则

图表统一通过 `LingJingChart.init(el, 'data_viz')` 初始化，禁止裸 `echarts.init()`。

**要求**：`scripts/echarts-theme-lingjing.js` 中必须新增 `data_viz` 主题定义，至少包含：
- series 色盘（基于 `--dv-*` Token 色板推算）
- grid / tooltip / legend 深色底适配样式
- 折线图默认 `areaStyle` 透明度 0.12，无端点
- 饼/环形图默认 `label.show: false`

---

## 七、审计规则

```
machine_enforcement:
  class_must_exist_in_style_entry: true
  reject_unknown_classes: true
  require_frame_shell: true          # dv-screen-root 必须在
  require_screen_root: true
  reject_style_tag_in_html: true
  reject_inline_style_attr: true
  reject_hardcoded_values: true      # 禁止 style="color: #xxx"
  resource_closure_ok: true          # 切图/图标资源已复制且可达
```

不检查：布局模式 / 页面类型 / DOM 嵌套链 / 模板对齐。

---

## 八、永久禁止规则类型

```
data_viz_screen 禁止引入以下规则类型：
  ✗ template-map / 模板分级 / 模板路由
  ✗ page_type_boundaries / 页面类型定义
  ✗ section_rhythm_contract / 一级板块枚举
  ✗ required_dom_chains / 硬 DOM 嵌套链
  ✗ layout_mode / 布局模式编号
  ✗ 非框架层的 layout_rule
```

违反此条的回退机制：若实现中遇到超出预期的情况，不得新增上述规则。  
正确的处理方式是：补充组件修饰符或扩展 Token 族，不动布局约束层。

---

## 九、执行顺序（一句话指令时）

```
① 识别 → "大屏/驾驶舱/态势" → scene = data_viz_screen
② 框架 → <div class="dv-screen-root">
③ 资产 → 复制 assets/data-viz/ 到调用方项目
④ 顶部 → dv-topbar（切图背景 + 系统名称 + 时间）
⑤ 内容 → 基于需求自由组合 dv-card，按标题自动选图标
⑥ 图表 → LingJingChart.init(el, 'data_viz')
⑦ Token → 全部使用 --dv-* 系列
⑧ 审计 → 跑 skill-audit，只检 Token/类名/框架壳/资源
```

**不需要读 scene_coverage_matrix.yml / template-map / playbook。**

---

## 十、地图配方体系（Map Recipe，不走组件注册）

> 地图不是 UI 组件（DOM 非手写，Leaflet/ECharts 运行时动态生成），因此不作 `class_registry` 纳入，不设 audit 结构检查。
> 地图按**图表配方（Chart Recipe）**处理，与 `LingJingChart.init()` 同等地位但独立体系。

### 纳入内容

| 类型 | 文件 | 说明 |
|------|------|------|
| GeoJSON 资产 | `assets/data-viz/maps/china_provinces.json` | 中国省界（GCJ-02 坐标系） |
| GeoJSON 资产 | `assets/data-viz/maps/world_countries.json` | 世界国界（航空大屏备选） |
| 初始化脚本 | `scripts/data-viz-map-init.js` | Leaflet 包装函数：离线瓦片配置、zoom 限制、容器样式、GCJ-02 坐标转换函数 |
| 地图 Token | `--dv-map-*` 系列 | 地图底色、边框、国界发光、标注色 |
| 配方文档 | `docs/reference/data-viz-map-recipes.md` | 配方 M1~M3 的 Leaflet/ECharts option 配置模板 |

### 地图 Token

```
--dv-map-bg: #060d1a               # 地图容器底色
--dv-map-border: 1px solid rgba(0,212,255,0.25)  # 地图容器描边
--dv-map-glow: #4a9eff             # 国界/边界发光色
--dv-map-hub-color: #ff9f43        # 主基地/核心站点标注色
--dv-map-trunk-color: #00d4ff      # 普通站点/二级标注色
--dv-map-label-color: #5a7a98      # 城市标签色
```

### 配方 M1：Leaflet 离线瓦片底图

```
用途: 内网部署大屏，无外网依赖
依赖: leaflet.js + leaflet.css（本地文件，随 skill 资源复制）
坐标约定: Leaflet 原生 [纬度, 经度]，业务数据 WGS-84 → GCJ-02 转换后叠加
```

### 配方 M2：航点/散点标注

```
用途: 机场、站点、设备位置等离散点位
实现: L.circleMarker + 多等级分色 + permanent Tooltip + 点击 Popup 详情
色板: --dv-map-hub-color / --dv-map-trunk-color
```

### 配方 M3：飞线/航线动画

```
用途: 飞行轨迹、物流路径、动态流向
实现: SVG DivIcon 飞机图标 + 路径插值动画 + 航线 tooltip 详情
```

### 地图容器约定

```html
<div class="dv-card-body">
  <div id="map-container" class="dv-map-container"></div>
</div>
```

`dv-map-container` 注册到 `class_registry.json`（容器级，audit 检查）。  
地图内部 Leaflet 动态 DOM 不设类名检查。

### 不纳入 skill 的

| 项目 | 原因 |
|------|------|
| 离线瓦片文件 | 100MB+，按项目服务器环境生成 |
| 高德/百度 API Key | 每个项目独立申请 |
| 业务坐标数据 | 运行时从接口获取 |
