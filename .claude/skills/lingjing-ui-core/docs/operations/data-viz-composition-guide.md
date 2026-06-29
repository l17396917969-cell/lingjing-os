# data_viz_screen 组合指南

> 本文件说明 data_viz_screen 场景的配方体系、组件选配优先级和常见场景组合。
> 真值源：`components/src/styles/03-layouts/scenes/data-viz-screen.css`

---

## 一、配方体系

### 配方 A — 三栏均衡（纯数据看板）

```
.dv-screen-root
  .dv-topbar
  .dv-panels
    .dv-panel.dv-panel--left   (25%)
    .dv-panel.dv-panel--center (flex:1)
    .dv-panel.dv-panel--right  (25%)
```

适用：运营分析、管理层看板、无地图纯数据驾驶舱。
参考：`examples/data-viz/data-viz-flight-situation.html`

---

### 配方 B — 全屏地图浮层（指挥中心式）

```
.dv-screen-root.dv-screen-root--overlay
  .dv-map-bg          ← echarts geo 全屏底图
  .dv-topbar
  .dv-overlay
    .dv-overlay__col  ← 左侧浮列 (340px)
    .dv-overlay__col  ← 右侧浮列 (340px)
```

适用：飞行态势、指挥中心、需要地图空间感的场景。中间大片地图自动露出。
参考：`examples/data-viz/data-viz-flight-overlay.html`

---

### 配方 C — 两栏（主从）

```
.dv-panels
  .dv-panel.dv-panel--primary   (60%)
  .dv-panel.dv-panel--secondary (flex:1)
```

适用：单一核心图表 + 辅助信息，左大右小。

---

### 配方 D — 单栏全宽

```
.dv-panels
  .dv-panel (flex:1)
```

适用：单图表全屏展示、演示模式。

---

## 二、组件选配优先级

| 信息类型 | 首选组件 | 备选 |
|---------|---------|------|
| 核心 KPI（含环比） | `dv-metric-grid` + `dv-metric__delta` | `dv-stat-grid` |
| 趋势时序 | `dv-chart-container`（echarts line） | — |
| 占比分布 | `dv-chart-container`（echarts pie） | — |
| 排行进度 | `dv-progress` + `dv-badge` | — |
| 结构化列表 | `dv-table` + `dv-table-scroll` | `dv-list` |
| 实时滚动播报 | `dv-marquee` + `dv-marquee__track` | — |
| 数据空态 | `dv-empty` + `dv-empty__icon` | — |
| 状态标签 | `dv-badge--success/warning/danger/info` | `dv-table__dot` |

**选配原则：**
1. 图表用 `LingJingChart.init(el, 'data_viz')`，禁止裸 `echarts.init`
2. 内容超 4 条且需持续更新 → 换 `dv-marquee` 轮播，不用手动滚动条
3. 同一卡内只放一类信息，不混排图表与列表
4. 进度排行：`dv-progress` + 百分比已能表达状态，不要同时加 `dv-badge`，二者择一

---

## 二点五、标题栏人格选配

| 场景人格 | 标题变体 | 典型配方 |
|---------|---------|---------|
| 指挥中心 / 态势感知 / 地图浮层 | `dv-card-title`（默认，有扫光动效） | 配方 B（overlay） |
| 运营看板 / 分析师 / 管理层 | `dv-card-title dv-card-title--plain`（无动效） | 配方 A（三栏） |

**规则：**
- 同一张大屏内所有卡片用同一种变体，不混用
- 中栏（`dv-panel--center`）内的 `--plain` 标题自动升大切图，无需额外操作
- 主图卡（`dv-card--primary`）默认款也会自动升大切图

---

## 三、常见场景组合

### 飞行/运营监控（无地图）

```
左栏: dv-metric-grid（KPI+环比） / dv-chart（7日折线）
中栏: dv-card--primary（30日趋势主图） / dv-progress 排行
右栏: dv-marquee 异常播报 / dv-chart（环形） / dv-progress 占用率
```

### 指挥中心（有地图）

```
底层: dv-map-bg（echarts geo + 飞线）
左浮列: dv-metric-grid / dv-chart 趋势 / dv-marquee 表格
右浮列: dv-marquee 告警列表 / dv-chart 占比 / dv-marquee 进度
```

### 设备/产线状态（工业）

```
左栏: dv-stat-grid（数值密度高） / dv-list（告警）
中栏: dv-chart 时序主图 / dv-table 设备明细
右栏: dv-progress 产线利用率 / dv-badge 状态汇总
```

---

## 四、轮播速度参考

| 内容行数 | 建议 duration |
|---------|--------------|
| 3–4 行  | 10–12s |
| 5–6 行  | 14–18s |
| 7–10 行 | 20–28s |

hover 自动暂停，方便用户读清内容。
