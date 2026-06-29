---
name: data-viz-screen
description: 可视化大屏 / 数据驾驶舱场景。组件驱动+轻约束模式，从框架壳+组件池自由组装，不靠模板。
trigger: ["大屏", "可视化大屏", "驾驶舱", "监控大屏", "态势大屏", "数据大屏"]
version: 1.0.0
date: 2026-06-24
---

# data_viz_screen — 可视化大屏场景

> **版本**: v1.0.0 | **日期**: 2026-06-24  
> **架构模式**: 组件驱动 + 轻约束（非模板驱动）  
> **样式入口**: `components/dist/lingjing-core-data-viz.css`  
> **关联文件**: 完整 spec 见 `spec.md`，设计背景见 `design-rationale.md`

---

## 一、执行协议

### PRE-GEN 声明

生成 HTML 前必须输出：

```text
[PRE-GEN]
scene       = data_viz
frame_shell = dv-screen-root + dv-topbar + dv-panels + dv-card
class_check = 所有输出类名须在 class_registry.json 中可查
```

### 资产落地（强制步骤，必须执行）

生成 HTML 前，必须执行以下命令复制全部依赖文件到调用方项目：

```bash
# 切图 + 图标 + GeoJSON
cp -r scenes/data-viz/assets/* 调用方项目/assets/lingjing/data-viz/

# CSS 样式
cp components/dist/lingjing-core-data-viz.css 调用方项目/assets/lingjing/

# JS 脚本（3 个，顺序固定）
cp scripts/echarts.min.js              调用方项目/js/
cp scripts/echarts-theme-lingjing.js   调用方项目/js/
cp scripts/data-viz-map-init.js        调用方项目/js/
```

HTML 中资源路径统一为：
```
CSS:  assets/lingjing/lingjing-core-data-viz.css
图标: assets/lingjing/data-viz/icons/xxx.webp
切图: assets/lingjing/data-viz/top-bar.png 等
地图: assets/lingjing/data-viz/maps/china_provinces.json, china_provinces_geojson.js
JS:   assets/lingjing/js/echarts.min.js 等
```

---

## 二、框架壳

就一层。内部布局自由组合。

```html
<div class="dv-screen-root">
  <!-- 全屏固定，100vw × 100vh，overflow: hidden -->
</div>
```

---

## 三、Token 体系（全部引用，禁止硬编码）

### 间距
| Token | 值 | 用途 |
|------|------|------|
| `--dv-screen-padding` | 20px | 屏幕边缘内边距 |
| `--dv-card-gap` | 10px | 卡片间间距 |

### 文字梯度
| Token | 值 | 用途 |
|------|------|------|
| `--dv-text-system-name` | 32px | 顶部系统名称 |
| `--dv-text-title` | 18px | 卡片标题 |
| `--dv-text-value` | 24px | 核心指标数值 |
| `--dv-text-label` | 13px | 指标标签 |
| `--dv-text-body` | 14px | 正文 |

### 卡片视觉
```css
--dv-card-border: 1px solid rgba(8, 142, 198, 0.30);
--dv-card-bg: linear-gradient(180deg, rgba(2,98,179,0.20), rgba(5,89,149,0.70));
--dv-card-blur: 10px;
--dv-corner-color: #1890ff;
--dv-corner-size: 10px;
```

---

## 四、组件池

### dv-topbar（顶部栏）
```
dv-topbar
├── dv-topbar__bg              ← 切图背景（top-bar.png）
├── dv-topbar__title           ← 系统名称，居中
└── dv-topbar__time            ← 时间显示，右侧自动更新
```

### dv-card（卡片容器）
最小 280×200px。不适合极宽极矮的内容条。
```
dv-card
├── dv-card-title              ← 标题栏（切图背景）
│   ├── dv-card-title__icon    ← 图标（语义自动匹配）
│   └── dv-card-title__text    ← 标题文字
└── dv-card-body               ← 毛玻璃内容区
```

**修饰符**：
| 修饰符 | 作用 |
|------|------|
| `dv-card--primary` | 主图卡：同栏内占双倍弹性空间(flex:2) |

**标题变体（注意区分默认与主动降级）**：
| 变体 | 切图 | 扫光 | 适用 |
|------|------|------|------|
| 默认（裸 `dv-card-title`） | `panel-header-small.png` | 有 | **大屏默认用这个，不要主动加修饰符** |
| `dv-card-title--plain` | `panel-header-plain-sm.png` | 无 | 人类手动降级入口。生成时不要主动写；整屏 >6 张由 dense 自动降级 |
| `dv-card-title--vivid` | `panel-header-small.png` | 有 | 人类强制高亮逃生口。弱模型不要写 |

**密度自动降级**：JS boot 检测整屏 `.dv-card` 总数，超过阈值（默认 6：7 张起）时自动挂载 `.dv-screen-root--dense`，CSS 将裸标题统一换成克制款。`--plain` / `--vivid` 显式修饰符不受 dense 影响。

中栏内 `dv-card-title--plain` 自动升大切图(`panel-header-large.png`)。

### dv-card-body 内容区组件

**dv-stat-row** — 主图卡顶部指标行（仅 `dv-card--primary` 内）
```html
<div class="dv-stat-row">
  <div class="dv-stat">
    <span class="dv-stat__value">3,842</span>
    <span class="dv-stat__label">累计架次</span>
  </div><!-- ×4 -->
</div>
```
`dv-stat__value` 修饰符：`--success` / `--warning` / `--danger`

**dv-metric-grid** — KPI 大图标指标卡组（2×2 网格）
```html
<div class="dv-metric-grid">
  <div class="dv-metric">
    <span class="dv-metric__icon-wrap">
      <img class="dv-metric__icon" src="assets/lingjing/data-viz/icons/旗帜.webp" alt="">
    </span>
    <span class="dv-metric__copy">
      <span class="dv-metric__label">当日架次</span>
      <span class="dv-metric__value">128</span>
      <span class="dv-metric__delta dv-metric__delta--up">↑ 6 较昨日</span>
    </span>
  </div>
</div>
```
`dv-metric__value` 修饰符：`--primary` / `--success` / `--warning` / `--danger`  
`dv-metric__delta` 修饰符：`--up`(绿) / `--down`(红)

**dv-odometer** — 数字滚动组件（指标数值动效）
```html
<span class="dv-odometer" id="odoXxx">3,842</span>
```
修饰符：`--success` / `--warning` / `--danger`（颜色语义同 `dv-stat__value`）。
JS 驱动：值变化时由 [odometer 脚本](#odometer-js) 添加 `--rolling` 触发 CSS 滚动动效。
字体等宽 `tabular-nums`，数字不跳位。

**dv-chart-container** — 单图表容器（flex:1）
```html
<div class="dv-chart-container" id="chartXxx"></div>
```

**dv-chart-row** — 多图横排
```html
<div class="dv-chart-row">
  <div class="dv-chart-container" id="chart0"></div>
  <div class="dv-chart-container" id="chart1"></div>
</div>
```

**dv-marquee** — 无限上滚轮播
```html
<div class="dv-marquee" style="--dv-marquee-duration:18s">
  <div class="dv-marquee__track">
    <!-- 内容 ×2（第二份 aria-hidden="true"） -->
  </div>
</div>
```
速度参考：5条=14s，10条=20s，进度条组=24s。hover 暂停。

**轮播进度条组**：用 `dv-marquee__progress-set` 包裹。

**轮播表格**（固定表头+滚动tbody）：
```html
<table class="dv-table dv-table--head-only">
  <colgroup><col class="dv-col--40"><col class="dv-col--30"><col class="dv-col--30"></colgroup>
  <thead>...</thead>
</table>
<div class="dv-marquee" style="--dv-marquee-duration:18s">
  <div class="dv-marquee__track">
    <table class="dv-table dv-table--body-only">...</table>
    <table class="dv-table dv-table--body-only" aria-hidden="true">...</table>
  </div>
</div>
```

列宽辅助类：`dv-col--40`(40%) / `dv-col--30`(30%) / `dv-col--24`(24%) / `dv-col--18`(18%)

**dv-badge** — 状态标签
| 修饰符 | 语义 |
|------|------|
| `dv-badge--success` | 绿，已完成/正常 |
| `dv-badge--warning` | 橙，滞后/待确认 |
| `dv-badge--danger` | 红，异常/中断 |
| `dv-badge--info` | 蓝，进行中/信息 |

> 进度排行列表内不建议同时显示 badge + 进度条，择一即可。

### dv-panel（面板容器，可选）
纯布局辅助，不设视觉样式。

---

## 五、布局参考配方（非强制模板）

审计不检查是否使用配方，只检查 Token/类名/框架壳。

```
配方 A（三栏监控型）：左25% | 中50% | 右25%
  典型: KPI卡组 + 地图/态势图 + 列表/详情卡

配方 B（两栏主次型）：左60% | 右40%
  典型: 大地图 + 右侧告警列表/指标卡组

配方 C（中央焦点型）：四周指标卡围绕中央大地图
  典型: 全屏态势地图 + 角落KPI浮动卡

配方 D（四栏均匀型）：4×25%
  典型: 多维度指标并排对比
```

不设 `layout_mode` 编号。Claude 可混合、增减、跨配方组合。

---

## 六、图标语义映射

映射表：`assets/icon-semantic-map.json`（30 个语义图标，不含底座）

匹配规则（三级优先级）：
1. `dv-card-title__text` 核心名词 → 直接匹配
2. `dv-card-body` 内标签文字 → 扫描匹配
3. 兜底 → `基础数据.webp`

---

## 七、图表规则

- 统一用 `LingJingChart.init(el, 'data_viz')`，禁止裸 `echarts.init`
- 颜色从 `var T = LingJingChart.getTokens('data_viz')` 取（`T.primary` / `T.success` / `T.warning` / `T.danger` / `T.textSecond` / `T.series[i]`），禁裸 hex
- 每个图表独立 try-catch，一图崩不拖全屏
- 容器：`<div class="dv-chart-container" id="chartXxx"></div>`
- 完整可粘贴配方见 [recipes/charts.md](recipes/charts.md)（gauge / line / bar / pie / progress-gauge）
- ⚠️ gauge 上禁止 markLine / markPoint / xAxis / yAxis 引用

### odometer 数字滚动 JS（可选，使用 dv-odometer 时粘贴）

```js
// ── odometer 数字滚动 ──
// 依赖：<span class="dv-odometer" id="odoXxx">初始值</span>
// 调用：Odometer.to('odoXxx', 5280);
var Odometer = {
  _els: {},
  init: function(id) {
    this._els[id] = document.getElementById(id);
    return this._els[id];
  },
  to: function(id, target, duration) {
    duration = duration || 600;
    var el = this._els[id] || this.init(id);
    if (!el || +el.textContent.replace(/,/g,'') === target) return;
    el.classList.add('dv-odometer--rolling');
    var start = +el.textContent.replace(/,/g,'') || 0;
    var startTime = null;
    var fmt = function(n) { return n.toLocaleString(); };
    var step = function(ts) {
      if (!startTime) startTime = ts;
      var p = Math.min((ts - startTime) / duration, 1);
      // easeOutCubic
      var val = start + (target - start) * (1 - Math.pow(1 - p, 3));
      el.textContent = fmt(Math.round(val));
      if (p < 1) { requestAnimationFrame(step); }
      else { el.classList.remove('dv-odometer--rolling'); }
    };
    requestAnimationFrame(step);
  },
  countUp: function(id) {
    // 自动从当前 DOM 值滚到 data-target 属性值
    var el = this._els[id] || this.init(id);
    var target = +el.getAttribute('data-target');
    if (target) this.to(id, target);
  }
};
```

> 用法：`<span class="dv-odometer" id="odoFleet" data-target="5280">0</span>` → `Odometer.countUp('odoFleet');`
> 不用 odometer 时此脚本可省略。

---

## 八、地图（ECharts geo，引入 DataVizMap）

### HTML 容器
```html
<div class="dv-map-container" id="map-container"></div>
```

### 必须引入的脚本
```html
<script src="js/echarts.min.js"></script>
<script src="js/echarts-theme-lingjing.js"></script>
<script src="js/data-viz-map-init.js"></script>
<script src="assets/lingjing/data-viz/maps/china_provinces_geojson.js"></script>
```
> `china_provinces_geojson.js` 将 GeoJSON 挂载到 `window.__chinaProvincesGeoJSON`，
> 用 `<script>` 加载而非 `fetch()`，兼容 `file:///` 和 HTTP 两种打开方式。

### 初始化（可复制粘贴）
```js
// GeoJSON 已通过 <script> 标签加载，直接从 window 取
var geojson = window.__chinaProvincesGeoJSON;
if (!geojson) { console.error('[data_viz] china_provinces_geojson.js 未加载'); }
else {
  var chart = DataVizMap.initEchartsGeo('#map-container', geojson, {
    mapName: 'china',
    roam: true,
    center: [104.5, 37.5],
    zoom: 1.15
  });
  // 添加散点系列——颜色按等级走 echarts-theme-lingjing.js 的 T 对象，禁裸 hex
  chart.setOption({
    series: [{
      type: 'scatter', coordinateSystem: 'geo',
      data: suppliers.map(function(s) {
        return { name: s.name, value: [s.lng, s.lat], symbolSize: s.size };
      })
    }]
  });
}
```

`dv-map-container` 在 class_registry 中（容器级），内部 DOM 不设检查。

---

## 九、审计规则

```yaml
machine_enforcement:
  class_must_exist_in_style_entry: true
  reject_unknown_classes: true
  require_frame_shell: true
  require_screen_root: true
  reject_style_tag_in_html: true
  reject_inline_style_attr: true
  reject_hardcoded_values: true
  resource_closure_ok: true
```

**不检查**：布局模式 / 页面类型 / DOM 嵌套链 / 模板对齐。

---

## 十、永久禁止清单

```
✗ template-map / 模板分级 / 模板路由
✗ page_type_boundaries / 页面类型定义
✗ section_rhythm_contract / 一级板块枚举
✗ required_dom_chains / 硬 DOM 嵌套链
✗ layout_mode / 布局模式编号
✗ 非框架层的 layout_rule
```

**遇到 edge case 的正确处理**：补充组件修饰符或扩展 Token，不动布局约束层。

---

## 十一、生成路径（Claude 执行流程）

```
收到需求
  ├─ ① 确认场景 → 触发词命中 → data_viz
  ├─ ② 读本文件 → 获取框架壳+组件池+Token+配方
  ├─ ③ ★ 复制资产（强制执行 §一 的全部 cp 命令）
  │     不执行此步 → 顶部栏/标题栏空白、图表无法渲染
  ├─ ④ 分析需求 → 拆出功能模块清单
  ├─ ⑤ ★ 组装 HTML（引用 §一 路径，引入 §八 的全部 JS 脚本标签）
  │     ⚠️ 不从 examples/ 下任何 .html 出发
  │     ⚠️ 不复制参考页结构、不克隆卡片排列
  │     ★ 必须包含以下 boot 片段（放在主 <script> 最末尾，resize 之前）：
  │        （阈值 DENSE_CARD_THRESHOLD = 6，超过则挂载 .dv-screen-root--dense）
  ├─ ⑥ （可选）看 examples/ 确认组件视觉效果
  │     ⚠️ 只看拐角、描边、间距，不看结构
  └─ ⑦ 跑 audit
       只检查：类名合规/Token引用/框架壳存在/资源可达
```

### 模板 boot 片段（必须粘贴到主 `<script>` 末尾）

```js
// ── density detect: 整屏卡片 > 阈值 → 自动降级克制款 ──
var DENSE_CARD_THRESHOLD = 6;
try {
  var root = document.querySelector('.dv-screen-root');
  if (root && root.querySelectorAll('.dv-card').length > DENSE_CARD_THRESHOLD) {
    root.classList.add('dv-screen-root--dense');
    console.info('[data_viz] 整屏 ' + root.querySelectorAll('.dv-card').length + ' 张卡，已自动降级克制款');
  }
} catch(e) { console.error('[data_viz] dense detect 失败:', e.message); }

// ── resize 防抖 ──
var dvResizeTimer;
window.addEventListener('resize', function() {
  clearTimeout(dvResizeTimer);
  dvResizeTimer = setTimeout(function() { LingJingChart.resizeAll(); }, 200);
});
```

---

## 十二、调用示例

用户："基于灵境规范，实现一个飞行态势大屏"

Claude 执行：
```
① scene = data_viz ✓
② dv-screen-root > dv-topbar + dv-panels(左/中/右) + dv-card × N
③ 图标从 icon-semantic-map 按标题自动匹配
④ 图表用 LingJingChart.init(el, 'data_viz')
⑤ 全部颜色/间距引用 --dv-* Token
⑥ audit PASS
```

## 十三、示例文件路径规范

> ⚠️ 新增示例页面时必须遵循，避免 `file://` 打开时 CSS/JS 404。

| 文件位置 | CSS 路径 | JS 路径 |
|---------|---------|--------|
| `scenes/data-viz/examples/*.html` | `../../../components/dist/lingjing-core-data-viz.css` | `../../../scripts/echarts.min.js` |
| `大屏验证0625/*.html`（仓库外） | `../lingjing-ui-core/components/dist/lingjing-core-data-viz.css` | `../lingjing-ui-core/scripts/echarts.min.js` |

**原因**：`file://` 协议下相对路径按文件系统层级解析，`../..` 从 `scenes/data-viz/examples/` 只能到 `scenes/`，到不了根目录的 `components/` 和 `scripts/`。必须用 `../../..` 三级。

## 十四、模板参考页

> 以下三个 .html 是成品参考，不是生成起点。Claude 不复制、不克隆、不基于它们改写。

| 模板 | 文件 | 布局 | 内容特征 |
|------|------|------|---------|
| A | `examples/data-viz-flight-situation.html` | 三栏 左3/中2/右3 | 7 张卡：KPI 指标、gauge、line、bar、异常轮播、环形图、progress |
| B | `examples/data-viz-flight-overlay.html` | 全屏地图 + 双侧浮层 | 地图底图 + 顶部栏 + KPI + 趋势 + 异常列表 + 指标卡 |
| C | `examples/data-viz-operations-dashboard.html` | 三栏 左3/中2/右3 | 8 张卡：gauge、line、横向排名柱、异常事件、雷达图、**3D 环图**、odometer+趋势、数据表格 |

> ⚠️ 模板 C 的 3D 环图需要额外引入 `echarts-gl` CDN，不是标准配方的一部分。
