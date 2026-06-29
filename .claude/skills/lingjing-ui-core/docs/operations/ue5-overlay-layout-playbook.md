# UE5 Overlay 布局决策卡

> **适用场景**：`ue5_overlay`（UE5 Web Overlay / 数字孪生叠加层）
> **样式入口**：`lingjing-core-ue5-overlay.css`
> **使用方法**：先读末尾"快速决策树"确定布局模式编号，再按下表选取参考文件，禁止绕过决策树直接套 quality_tracking。
>
> | 布局模式 | 参考文件 |
> |---|---|
> | 模式 1 — 单 HUD | `examples/ue5-overlay/ue5_overlay_data_viz.html` |
> | 模式 2 — HUD + 侧边详情面板 | `examples/ue5-overlay/ue5_overlay_quality_tracking.html` |
> | 模式 3 — HUD + 告警中心 | `examples/ue5-overlay/ue5_overlay_dashboard.html` |
> | 模式 4 — 紧急横幅（叠加） | 无独立文件，见本文 §布局模式4 骨架代码 |
> | 模式 5 — 双侧面板 + 底部 Dock | `examples/ue5-overlay/ue5_overlay_sidepanel_dock_layout.html` |

---

## 核心设计原则

1. **视口优先**：深色主题以玻璃拟态透明度为主，浅色主题以轻雾白 / 低遮挡浅色面板为主；两者都不得用大面积重实色块覆盖三维核心视野
2. **层级分离**：通过 `ue5-overlay-layer--*` 控制 z-index，HUD → Marker → Detail → Critical 逐层递增
3. **框架强一致**：`ue5-overlay-root` 骨架禁止自建替代，面板必须在骨架内排布
4. **低干扰**：世界标注 / 告警信息不得覆盖三维中央视野核心区域
5. **主题不分叉**：`dark / light` 只是同一 Overlay 体系的主题变体，不是新的 `layout_mode`；必须复用同一套骨架、组件类名与审计规则，通过 `html[data-theme="dark|light"]` 切换 token

### 色彩引导契约

- UE5 信息看板允许比 B 端使用更丰富的颜色，但颜色必须承担“注意力分发”职责，而不是把整页染成一片装饰色。
- 默认色彩分工应保持稳定：`danger / critical = 立即处置`、`warning = 时间窗口 / 风险逼近`、`success = 已稳定 / 可放心`、`info / brand = 协同完成 / 系统联动 / 可继续下钻`。
- 大面积面板底色仍以中性玻璃底为主，语义色优先落在 `critical-strip`、`topbar-hud__stat-*`、`alert-center__drawer-*`、`detail-panel__metric-*`、`world-marker--*` 等“决策节点”上；禁止把所有卡片都刷成高饱和蓝灰或全量状态色。
- 决策节点通过 box-shadow 语义光晕实现注意力梯度：stat--critical > stat--warning > metric--critical > summary-card--critical > metric--warning。光晕强度由组件 CSS 统一控制，调用方不应自行覆写。
- Mode 3 代表模板至少应同时出现 3 类以上语义色，并且能让用户一眼区分“主任务、次级风险、稳定状态、协同信息”；如果整页只靠单一蓝灰搭建，则不应作为后续派生模板。
- 同一页面中，红色数量必须最少但权重最高；橙色用于提醒时间敏感；绿色用于表达恢复和稳定；蓝色用于表达联动、信息流与可继续探索的上下文。
- 模板母版默认保持左右两侧主面板的结构平权，不预设“左强右弱”或“右强左弱”；真正的业务重心应由调用方通过内容密度、模块数量与状态优先级自行决定。

### Gap 契约

- UE5 模板层一级布局 `gap` 必须使用单值标尺，禁止在模板层写 `纵向 gap / 横向 gap` 两套值。
- 默认模板间距为 `16px`。
- 断点允许统一降档，但同一断点下仍必须保持单值：
  - `max-width: 1366px` -> `14px`
  - `max-height: 860px` -> `12px`
  - `max-height: 720px` -> `10px`
- 应用范围包括：`ue5-overlay-safe-area`、`topbar-hud` 的模板级网格、Mode 4 紧急横幅、Mode 5 双侧面板 + Dock 的页面级布局。
- 组件内部的原子级排版间距可按内容语义单独定义，但不得反向污染模板层一级布局契约。

### 三维场景层

- UE5 Overlay 的背景层使用真实 WebGL 三维场景（Three.js），不再使用静态 PNG 占位图。
- 默认场景初始化模块：`examples/ue5-overlay/ue5-overlay-scene-init.js`（export `initScene(canvas)`），包含：航空总装车间主体、7 工位结构散布、地面参考网格、语义色点光源、大气雾、缓慢旋绕相机、面板 hover 暂停自动旋转。
- 项目调用 skill 时，**必须替换**默认场景为实际业务三维场景。替换方式：
  1. 保持 HTML 中的 `<canvas class="ue5-overlay-scene-canvas">` 不变；
  2. 将 `<script type="importmap">` + `<script type="module">` 中的 `import { initScene } from './ue5-overlay-scene-init.js'` 改为引用自己的场景初始化模块；
  3. 自有模块必须导出与 `initScene(canvas) → { renderer, scene, camera, controls, dispose }` 同签名的函数。
- 场景脚本规范：
  - 渲染器必须传入模板提供的 `canvas`，不得自行创建 `<canvas>` 或追加 DOM；
  - 必须返回 `dispose()` 函数，释放 WebGL 上下文、几何体、材质、事件监听；
  - 动画节奏应极缓（旋绕周期约 60–90s），禁止高频闪烁或剧烈运镜，避免分散信息叠加层的注意力；
  - 场景底色应与 UE5 深色主题氛围一致（默认 `#070b12`），项目可调但不应与信息面板形成强对比撞色。

---

## 必须骨架（顶层结构）

所有 UE5 Overlay 页面必须以此为根：

```html
<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <link rel="stylesheet" href="[路径]/lingjing-core-ue5-overlay.css">
</head>
<body>
  <main class="ue5-overlay-root">
    <!-- 背景层：固定大气渐变 -->
    <div class="ue5-overlay-background"></div>
    <!-- 三维 canvas（直系子元素，z-index:6，在 grid/center-guard 之上、safe-area 之下） -->
    <canvas class="ue5-overlay-scene-canvas"></canvas>
    <!-- 视口容器：承载 marker、grid、center-guard 等叠加元素 -->
    <div class="ue5-overlay-viewport"></div>
    <!-- 网格线装饰（可选） -->
    <div class="ue5-overlay-grid"></div>
    <!-- 中央保护区（防止内容挡住核心视野） -->
    <div class="ue5-overlay-center-guard"></div>

    <!-- 系统栏（默认必须保留；仅 PRD 明确"无顶部导航"时才省略） -->
    <header class="ue5-overlay-system-bar">…</header>

    <!-- 安全区：所有 HUD / 面板必须在此内 -->
    <!-- 无 HUD 的极简页可直接使用基础类；带 HUD 的页面必须显式叠加模式类 -->
    <section class="ue5-overlay-safe-area">
      <!-- minimal / 无 HUD：可直接放 world-marker / detail-panel 等 -->
      <!-- 带 HUD：必须改为 --with-hud / --quality / --context-locked 中的一种 -->
    </section>
  </main>
</body>
</html>
```

**主题契约**：

- UE5 Overlay 页面必须在 `<html>` 上显式声明 `data-theme="dark"` 或 `data-theme="light"`。
- `light` 主题不是“浅色尝试草稿”或“另一套组件前缀”，而是现有 `ue5-overlay-root / topbar-hud / alert-center / detail-panel / world-marker / layer-switcher` 的同构主题。
- 禁止发明 `ue5-light-*`、`overlay-light-*` 之类第二套 DOM 体系；浅色只允许通过 token 覆写实现。
- 当 PRD 只要求“浅色信息叠加层”时，仍应先按 Mode 1/2/3/5 判型，再叠加 `data-theme="light"`，而不是把浅色误判成新 mode。

**层级类对应关系**：

| 类名 | 用途 | z-index 语义 |
|------|------|-------------|
| `ue5-overlay-layer--ambient` | 环境装饰层（网格、背景效果） | 最底层 |
| `ue5-overlay-layer--marker` | 世界标注层 | 中间层 |
| `ue5-overlay-layer--hud` | HUD 顶部信息层 | 较高层 |
| `ue5-overlay-layer--detail` | 详情面板层 | 高层 |
| `ue5-overlay-layer--critical` | 紧急告警层 | 最高层 |

---

## 布局模式 1 — 单 HUD 模式（监控大屏）

**典型需求**：顶部状态栏 + 三维场景全屏 + 少量关键指标

```
┌─────────────────────────────────────────────────────────────┐
│ topbar-hud（顶部 HUD：标题 + KPI 信号条 + 操作按钮）       │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│              三维场景（ue5-overlay-viewport）               │
│                                                             │
│  world-marker  world-marker  world-marker                   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**骨架代码**：

```html
<section class="ue5-overlay-safe-area ue5-overlay-safe-area--with-hud">
  <!-- HUD 顶部区 -->
  <div class="topbar-hud ue5-overlay-panel ue5-overlay-layer ue5-overlay-layer--hud">
    <div class="topbar-hud__headline">
      <h1 class="topbar-hud__title">系统标题</h1>
      <p class="topbar-hud__subtitle">副标题描述</p>
    </div>
    <!-- 信号指标条 -->
    <div class="topbar-hud__signal-strip">
      <div class="topbar-hud__stat topbar-hud__stat--info">
        <span class="topbar-hud__stat-label">任务数</span>
        <span class="topbar-hud__stat-value">128</span>
      </div>
      <div class="topbar-hud__stat topbar-hud__stat--success">
        <span class="topbar-hud__stat-label">完成率</span>
        <span class="topbar-hud__stat-value">94%</span>
      </div>
      <div class="topbar-hud__stat topbar-hud__stat--warning">
        <span class="topbar-hud__stat-label">预警</span>
        <span class="topbar-hud__stat-value">3</span>
      </div>
    </div>
    <div class="topbar-hud__actions">
      <div class="topbar-hud__button-group">
        <button class="topbar-hud__button">刷新</button>
        <button class="topbar-hud__button">导出</button>
      </div>
    </div>
  </div>

  <!-- 世界标注（叠加在三维场景上） -->
  <div class="world-marker ue5-overlay-layer ue5-overlay-layer--marker" data-status="warning">
    <div class="world-marker__label">
      <span class="world-marker__title">S4 对接工位</span>
      <span class="world-marker__status">预警</span>
    </div>
  </div>
</section>
```

**推荐 Level**：Level 1（模板直用）。

---

## 布局模式 2 — HUD + 侧边详情面板（质量追踪模式）

**典型需求**：顶部 HUD + 右侧详情面板 + 世界标注

```
┌─────────────────────────────────────────────────────────────┐
│ topbar-hud--with-sidepanel（顶部 HUD）                     │
├────────────────────────────────────┬────────────────────────┤
│                                    │  detail-panel          │
│  三维场景 + world-marker           │  （右侧详情面板）      │
│                                    │                        │
└────────────────────────────────────┴────────────────────────┘
```

**骨架代码**：

```html
<section class="ue5-overlay-safe-area ue5-overlay-safe-area--quality">
  <!-- 顶部 HUD：Mode 2 需同时声明 --with-sidepanel + --quality -->
  <div class="topbar-hud topbar-hud--with-sidepanel topbar-hud--quality ue5-overlay-panel ue5-overlay-layer ue5-overlay-layer--hud">
    <div class="topbar-hud__headline">
      <h1 class="topbar-hud__title">页面标题</h1>
    </div>
    <div class="quality-hud-strip">…</div>
    <div class="topbar-hud__actions">…</div>
  </div>

  <!-- 世界标注 -->
  <div class="world-marker ue5-overlay-layer ue5-overlay-layer--marker" data-status="critical">
    <div class="world-marker__label world-marker__label-top">
      <span class="world-marker__icon"><i data-lucide="alert-triangle"></i></span>
      <span class="world-marker__title">问题工位</span>
    </div>
  </div>

  <!-- 右侧详情面板 -->
  <aside class="detail-panel quality-cause-panel ue5-overlay-panel ue5-overlay-layer ue5-overlay-layer--detail">
    <div class="detail-panel__header">
      <div class="detail-panel__title-group">
        <h2 class="detail-panel__title">根因诊断</h2>
      </div>
      <span class="detail-panel__status">根因</span>
    </div>
    <div class="detail-panel__body">
      <section class="detail-panel__section">
        <h3 class="detail-panel__section-title">证据拼图</h3>
        <!-- 内容 -->
      </section>
      <div class="detail-panel__footer">
        <button class="detail-panel__footer-action detail-panel__footer-action--primary" type="button">查看根因链路</button>
      </div>
    </div>
  </aside>
</section>
```

**推荐 Level**：Level 1~2。

---

## 布局模式 3 — HUD + 告警中心（多面板模式）

**典型需求**：顶部 HUD + 左侧或底部告警面板 + 多个世界标注

```
┌─────────────────────────────────────────────────────────────┐
│ topbar-hud                                                  │
├─────────────────────────────────────────────────────────────┤
│  alert-center（告警列表）        │  三维场景 + markers     │
└─────────────────────────────────────────────────────────────┘
```

**骨架代码**：

```html
<section class="ue5-overlay-safe-area ue5-overlay-safe-area--context-locked">
  <div class="topbar-hud topbar-hud--context-locked ue5-overlay-panel ue5-overlay-layer ue5-overlay-layer--hud">…</div>

  <!-- 告警中心面板 -->
  <div class="alert-center ue5-overlay-panel ue5-overlay-layer ue5-overlay-layer--detail">
    <div class="alert-center__header">
      <span class="alert-center__title">实时告警</span>
    </div>
    <ul class="alert-center-list">
      <li class="alert-center-item">
        <!-- 告警条目内容 -->
        <span>告警描述</span>
      </li>
    </ul>
  </div>

  <!-- 世界标注（可多个） -->
  <div class="world-marker ue5-overlay-layer ue5-overlay-layer--marker" data-status="critical">…</div>
  <div class="world-marker ue5-overlay-layer ue5-overlay-layer--marker" data-status="success">…</div>
</section>
```

**推荐 Level**：Level 2。

**主题说明**：

- Mode 3 可以使用 `dark` 或 `light` 主题，但两者都必须保留 `alert-center` 作为核心壳。
- “浅色”不等于“壳变轻”或“只剩 HUD + 单侧面板”；若缺少 `alert-center`，应降级为 Mode 2，而不是自称浅色 Mode 3。

---

## 布局模式 4 — 紧急告警模式（Critical Banner）

**典型需求**：触发紧急状态时，全屏叠加关键信息条

```
┌─────────────────────────────────────────────────────────────┐
│  ue5-critical-banner（红色紧急横幅，最高层）                │
├─────────────────────────────────────────────────────────────┤
│  正常布局（模式 1~3）                                       │
└─────────────────────────────────────────────────────────────┘
```

**骨架代码**：

```html
<!-- 紧急横幅：放在 ue5-overlay-safe-area 内顶层 -->
<div class="ue5-critical-banner ue5-overlay-layer ue5-overlay-layer--critical">
  <div class="topbar-hud__critical-strip">
    <div class="topbar-hud__critical-main">
      <span class="topbar-hud__critical-title">⚠ P1 紧急：S4 工位冻结</span>
      <span class="topbar-hud__critical-meta">触发时间：22:18 · 影响范围：3 工位</span>
    </div>
    <div class="topbar-hud__critical-actions">
      <button class="topbar-hud__critical-action topbar-hud__critical-action--primary">立即处置</button>
      <button class="topbar-hud__critical-action">查看详情</button>
    </div>
  </div>
</div>

<!-- 底部 Dock 操作区（可选） -->
<div class="ue5-overlay-bottom-dock">
  <div class="ue5-overlay-dock-group">
    <button class="ue5-overlay-dock-button"><i data-lucide="layers"></i> 图层</button>
    <button class="ue5-overlay-dock-button"><i data-lucide="map"></i> 视角</button>
  </div>
  <span class="ue5-overlay-dock-status">系统正常</span>
  <span class="ue5-overlay-dock-time">22:18:34</span>
</div>
```

**推荐 Level**：Level 2~3（需与业务告警逻辑联动）。

---

## 布局模式 5 — 双侧面板 + 底部时间轴（数字孪生监控全布局）

**典型需求**：左侧数据面板 + 中央三维场景 + 右侧详情/告警面板 + 底部时间轴，无或有顶部系统栏。最大化三维场景可视区域的同时提供完整的监控信息层。

```
┌─────────────────────────────────────────────────────────────────┐
│ ue5-overlay-system-bar（系统顶部导航栏，默认必须保留）           │
├──────────────────┬──────────────────────────┬───────────────────┤
│  detail-panel    │  三维场景中央区域         │  detail-panel     │
│  （左侧面板）    │  ue5-overlay-viewport     │  （右侧面板）     │
│                  │  world-marker × N         │                   │
│                  │  ue5-overlay-center-guard │                   │
├──────────────────┴──────────────────────────┴───────────────────┤
│  ue5-overlay-bottom-dock（底部时间轴/快捷操作，高度约 100-140px）│
└─────────────────────────────────────────────────────────────────┘
```

**布局关键规则**：

1. Mode 5 属于 `limited` 特例页：基础骨架仍是 `ue5-overlay-safe-area`，但页面级 CSS 需将其覆写为 `display:flex; flex-direction:column`，内部分为"面板行"和"底部 dock"两层
2. "面板行"设置 `display:flex; flex-direction:row; flex:1`，左右 `detail-panel` 固定宽度，中央区域 `flex:1` 自适应
3. `ue5-overlay-bottom-dock` 固定高度（建议 `100px`–`140px`），`flex-shrink:0`，不参与自适应
4. 左右 `detail-panel` 设置 `display:flex; flex-direction:column`，`detail-panel__body` 设 `flex:1; overflow-y:auto`
5. `ue5-critical-banner` 是条件组件，**无告警时 `display:none`**，`detail-panel__body` 会自动填满

**骨架代码**：

```html
<!-- 系统顶部导航栏（默认必须保留） -->
<header class="ue5-overlay-system-bar">
  <!-- brand-mark 显示 logo（background-image: assets/logo_3d.png），禁止替换为 Lucide 图标 -->
  <div class="ue5-overlay-system-bar__brand">
    <span class="ue5-overlay-system-bar__brand-mark" aria-hidden="true"></span>
    <div class="ue5-overlay-system-bar__brand-copy">
      <span class="ue5-overlay-system-bar__brand-name">系统名称</span>
      <span class="ue5-overlay-system-bar__brand-subtitle">副标题</span>
    </div>
  </div>
  <nav class="ue5-overlay-system-bar__nav">
    <a class="ue5-overlay-system-bar__nav-item">模块一</a>
    <a class="ue5-overlay-system-bar__nav-item">模块二</a>
  </nav>
  <div class="ue5-overlay-system-bar__meta">
    <span class="ue5-overlay-system-bar__meta-item">
      <i class="ue5-overlay-system-bar__meta-dot"></i>系统正常
    </span>
    <span class="ue5-overlay-system-bar__meta-item" id="sysTime">00:00:00</span>
  </div>
</header>

<section class="ue5-overlay-safe-area" style="display:flex; flex-direction:column; flex:1;">

  <!-- 面板行：左面板 + 中央场景 + 右面板 -->
  <div style="display:flex; flex-direction:row; flex:1; overflow:hidden;">

    <!-- 左侧面板 -->
    <aside class="detail-panel detail-panel--pinned ue5-overlay-panel ue5-overlay-layer ue5-overlay-layer--detail"
           style="width:var(--ue5-overlay-left-width,332px); display:flex; flex-direction:column;">
      <div class="detail-panel__header">
        <div class="detail-panel__title-group">
          <h1 class="detail-panel__title">面板标题</h1>
          <span class="detail-panel__eyebrow">标识徽章</span>
        </div>
        <div class="detail-panel__meta">说明文字</div>
      </div>
      <!-- body 填满剩余高度 -->
      <div class="detail-panel__body" style="flex:1; overflow-y:auto;">
        <div class="detail-panel__section">
          <h2 class="detail-panel__section-title">数据分区一</h2>
          <!-- detail-panel__metrics / __list / charts-grid--single ... -->
        </div>
      </div>
    </aside>

    <!-- 中央三维场景区（透明，UE5 视口穿透） -->
    <div style="flex:1; position:relative;">
      <!-- world-marker 叠加在三维场景上 -->
      <div class="world-marker ue5-overlay-layer ue5-overlay-layer--marker world-marker--info">
        <div class="world-marker__card">
          <span class="world-marker__title">标注点</span>
          <span class="world-marker__status">状态</span>
        </div>
      </div>
    </div>

    <!-- 右侧面板 -->
    <aside class="detail-panel detail-panel--pinned ue5-overlay-panel ue5-overlay-layer ue5-overlay-layer--detail"
           style="width:var(--ue5-overlay-right-width,360px); display:flex; flex-direction:column;">
      <!-- 条件告警横幅：无告警时 display:none -->
      <div class="ue5-critical-banner" style="display:none;">
        <span class="ue5-critical-banner__pill">告警</span>
        <strong class="ue5-critical-banner__title">告警标题</strong>
        <p class="ue5-critical-banner__copy">告警详情</p>
        <div class="ue5-critical-banner__actions">
          <button class="ue5-critical-banner__action ue5-critical-banner__action--primary">处置</button>
        </div>
      </div>
      <!-- body 填满剩余高度（banner display:none 后自动顶上） -->
      <div class="detail-panel__body" style="flex:1; overflow-y:auto;">
        <div class="detail-panel__section">
          <h2 class="detail-panel__section-title">数据分区一</h2>
        </div>
      </div>
    </aside>

  </div>

  <!-- 底部时间轴 / 停靠区（固定高度，不参与 flex 伸缩） -->
  <div class="ue5-overlay-bottom-dock" style="flex-shrink:0; height:120px;">
    <div class="ue5-overlay-dock-group">
      <button class="ue5-overlay-dock-button">操作一</button>
    </div>
    <span class="ue5-overlay-dock-status">系统正常</span>
    <span class="ue5-overlay-dock-time" id="dockTime">00:00</span>
    <!-- pj-ue5-timeline 项目扩展时间轴放在此处 -->
  </div>

</section>
```

> **内联 `style` 说明**：骨架中的 `display:flex`、`flex:1`、`overflow` 等布局属性为框架层必需属性，应在调用方项目 CSS 中对对应类名统一定义，此处仅以内联形式标示意图。

**推荐 Level**：Level 2~3（双侧面板为高度定制布局，通常需要项目级扩展）。

---

## world-marker 状态规范

`data-status` 属性驱动世界标注颜色，无需额外类：

| `data-status` 值 | 视觉含义 | 典型场景 |
|---------|---------|---------|
| `critical` | 红色 / 紧急 | P1 故障、工位冻结 |
| `warning` | 黄色 / 预警 | 待确认问题、参数偏差 |
| `success` | 绿色 / 正常 | 工位正常运行 |
| `info` | 蓝色 / 信息 | 一般状态标注 |
| _(不设)_ | 默认白色 | 中性信息 |

---

## topbar-hud 变体修饰类

| 修饰类 | 含义 |
|--------|------|
| `topbar-hud--with-sidepanel` | 为右侧详情面板留出空间 |
| `topbar-hud--compact` | 紧凑模式，减小 HUD 高度 |
| `topbar-hud--context-locked` | 上下文锁定状态（视角已固定某工位） |
| `topbar-hud--degraded` | 降级模式（数据链路中断） |
| `topbar-hud--quality` | 质量场景专用样式 |

---

## 通用禁止做法

| 类型 | 禁止行为 | 正确替代 |
|------|---------|---------|
| 根容器替换 | `<div class="lj-overlay-root">` | 必须 `<main class="ue5-overlay-root">` |
| 骨架绕过 | 面板直接放在 `body` 下 | 必须在 `ue5-overlay-safe-area` 内 |
| 内联定位 | `style="top:200px; left:300px"` | 通过 `ue5-overlay-layer--*` + CSS 变量定位 |
| 实色块遮挡 | 大面积 `background:#000` 面板 | 使用 `ue5-overlay-panel`（含玻璃拟态透明度） |
| demo_only 类 | `world-marker--demo-a/b` | 用业务语义修饰符 + `data-status` |
| 替换 HUD 体系 | 自建 `.my-hud / .custom-topbar` | 必须用 `topbar-hud` 及其子类 |
| **critical-strip 多余包裹** | 在 `topbar-hud__critical-strip` 外再套一层 `<div class="critical-wrapper">` 等容器 | `topbar-hud__critical-strip` 本身即为横幅容器，直接放置内容；多余包裹会破坏宽度和定位 |
| **底部 Dock 直接使用** | 仅写 `<div class="ue5-overlay-bottom-dock">` 不做 CSS 覆写 | 库默认样式为胶囊形 `inline-flex`，必须在页面 `<style>` 中覆写（见下方说明） |

### 底部 Dock 必要 CSS 覆写

库的 `.ue5-overlay-bottom-dock` 默认是 **胶囊按钮组**（`inline-flex; align-items:center; justify-self:center; border-radius:full`），用作布局容器时必须全部覆写，否则：
- `justify-self:center` → dock 宽度缩为内容宽，时间轴宽度塌缩为 **0px**（绝对定位子元素全部不可见）
- `align-items:center` → 子项不能撑满全宽

**必须添加的覆写：**

```css
.ue5-overlay-bottom-dock {
  /* Grid 放置 */
  grid-column: 1 / 4;
  grid-row: 2;
  justify-self: stretch;    /* ⚠️ 覆写库的 justify-self:center，否则宽度塌缩 */
  align-self: stretch;      /* 覆写库的 align-self:end */

  /* 容器布局 */
  display: flex !important; /* 覆写库的 inline-flex */
  flex-direction: column;
  align-items: stretch;     /* 覆写库的 align-items:center，子项填满全宽 */

  /* 外观 */
  border-radius: 0;         /* 覆写库的 pill 圆角 */
  padding: 0;
  overflow: hidden;         /* 防止时间轴标签溢出 dock 上边界 */
}
```

> 若时间轴内含 `transform: translateX(-50%)` 的绝对定位子元素，还需在时间轴容器上加 `contain: layout paint`，防止 CSS Transform 绕过 `overflow:hidden` 的裁切范围。

---

## 快速决策树

```
新 UE5 Overlay 页面
│
├─ 第一步：有没有顶部系统导航？
│   ├─ 有（默认）→ 保留 ue5-overlay-system-bar
│   └─ PRD 明确说"全屏无 UI 框架" → 才可省略
│
├─ 只需顶部 HUD + 世界标注，无侧边面板？
│   └─ 布局模式 1（单 HUD）
│
├─ 需要一侧详情面板（单侧）？
│   └─ 布局模式 2（HUD + 单侧详情面板）
│
├─ 需要多条告警列表？
│   └─ 布局模式 3（HUD + 告警中心）
│
├─ 需要左右双侧面板 + 底部时间轴？
│   └─ 布局模式 5（双侧面板 + 底部 dock，数字孪生监控全布局）
│
├─ 需要响应紧急状态 / P1 告警？
│   └─ 在已有布局上叠加 布局模式 4（Critical Banner）
│
└─ 需要浅色信息叠加层？
    └─ 保持当前已判定的 Mode，不新增页型；在 <html> 上声明 data-theme="light"
```

### Stop & Ask 触发条件

以下情况 AI 不得自动判定模板，必须向用户确认后再继续：

| # | 触发条件 | 为什么必须问 | 问什么 |
|---|----------|-------------|--------|
| 1 | 用户同时提到"告警中心"和"详情面板"且**未明确主次** | 两者可在同一页面共存（如 engine_test），但需明确哪个是主要信息流 | "报警处置为主还是设备详情查阅为主？" |
| 2 | 用户提到"Dock / 底部时间轴 / 双屏 / 驾驶舱 / cockpit" | 这属于 Mode 5 特例，不能从 Mode 3 自动升级 | "确认是否确实需要双侧面板 + Dock 的全布局，还是只需单侧信息？" |
| 3 | PRD 描述模糊，只说"需要叠加层"但没提任何面板 | 无法判定模板，盲目选默认会漏需求 | "是否需要 HUD 指标卡？告警列表？详情面板？标注层？" |
| 4 | 用户要求"和上次一样"但当前对话无上次页面上下文 | 可能无意中落入默认 trap | "先确认上一次实际使用的模板和关键模块。" |
| 5 | 需求关键词同时命中两个模板的信号 | 如"数据分析 + 质量追踪" → engine_test/Viz + quality_tracking 都匹配 | "这个页面的主场景是数据分析还是质量管控？" → 按主场景选模板，其余模块按需叠加 |
| 6 | 模糊需求 + 深度路径触发 | 如"建一个发动机监控页" — 只提到领域但没提模块 | "需要展示哪些信息？KPI 指标卡？振动雷达图？推力趋势图？告警记录？" → 枚举一个正例模板的典型模块让用户选择 |
| 7 | 用户描述是"和 dashboard 一样但加底部 dock" | 标准的 Mode 3→5 升级需求，但 docking 组件如何交互需确认 | "底部 dock 是时间轴联动还是数据下钻面板？dock 区要和左侧还是右侧面板联动？" |
