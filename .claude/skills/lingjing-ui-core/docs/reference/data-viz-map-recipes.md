# data_viz_screen 地图配方手册

> 地图走 echarts geo（非 Three.js，零额外依赖）。
> GeoJSON 真相源：`assets/data-viz/maps/china_provinces.json`

---

## M1 — 离线省级底图

最常用配方：省级底图 + 区域渐变填充 + 中心径向光晕。

```js
fetch('assets/lingjing/data-viz/maps/china_provinces.json')
  .then(r => r.json())
  .then(geo => {
    echarts.registerMap('china_dv', geo);

    // 读 token（禁止硬编码颜色）
    const blueRgb = getComputedStyle(document.documentElement)
                      .getPropertyValue('--color-aero-blue-rgb').trim();

    LingJingChart.init('#chartMap', 'data_viz').setOption({
      geo: {
        map: 'china_dv',
        roam: false,
        layoutCenter: ['50%', '62%'],  // 让中国居中铺大
        layoutSize: '92%',
        label: { show: false },
        itemStyle: {
          // 顶亮→底暗线性渐变，假体积感；不用 shadowBlur（35 省辉光叠加会糊成雾）
          areaColor: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: `rgba(${blueRgb}, 0.28)` },
            { offset: 1, color: `rgba(${blueRgb}, 0.08)` }
          ]),
          borderColor: `rgba(${blueRgb}, 0.55)`,
          borderWidth: 1
        },
        emphasis: {
          label: { show: false },
          itemStyle: {
            areaColor: `rgba(${blueRgb}, 0.32)`,
            borderWidth: 1.4
          }
        }
      },
      series: []
    });
  });
```

**背景底纹**（经纬网格 + 径向光晕，纯 CSS 零切图）已内置在 `.dv-map-bg::before/::after`，
将 `<div class="dv-map-bg" id="chartMap">` 即可自动获得。

---

## M2 — 城市散点标注

在 M1 基础上叠加涟漪散点。

```js
const hubs = [
  { name: '上海', value: [121.47, 31.23, 60] },
  { name: '西安', value: [108.95, 34.27, 48] },
  { name: '成都', value: [104.07, 30.67, 42] },
  { name: '北京', value: [116.40, 39.90, 55] },
];

const cyan = getComputedStyle(document.documentElement)
               .getPropertyValue('--theme-secondary').trim();

// 追加到 series 数组
series.push({
  type: 'effectScatter',
  coordinateSystem: 'geo',
  zlevel: 3,
  data: hubs,
  symbolSize: v => v[2] / 5,                    // 按业务量缩放
  rippleEffect: { scale: 2.8, brushType: 'stroke', period: 3.5 },
  itemStyle: { color: cyan },
  label: {
    show: true,
    formatter: '{b}',
    position: 'right',
    fontSize: 11
  }
});
```

---

## M3 — 飞线航线（三档）

三档飞线对齐 FOC ROUTE_TIER：在飞 / 计划 / 已完成。

```js
const routes = [
  { coords: [[121.47,31.23],[108.95,34.27]], status: 'flying' },
  { coords: [[116.40,39.90],[108.95,34.27]], status: 'planned' },
  { coords: [[121.47,31.23],[113.26,23.13]], status: 'completed' },
];

const cyan  = getComputedStyle(document.documentElement).getPropertyValue('--theme-secondary').trim();
const accent = getComputedStyle(document.documentElement).getPropertyValue('--theme-accent').trim();
const amber  = getComputedStyle(document.documentElement).getPropertyValue('--warning-base').trim();

const tier = {
  flying:    { c1: cyan,   c2: accent, base: 0.42, width: 1.6, period: 4,  trail: 0.7, sym: 5 },
  planned:   { c1: amber,  c2: cyan,   base: 0.32, width: 1.2, period: 6,  trail: 0.5, sym: 4 },
  completed: { c1: '#6688aa', c2: cyan, base: 0.22, width: 0.8, period: 9, trail: 0.4, sym: 3 }
};

const lineSeries = ['flying','planned','completed'].map(status => {
  const c = tier[status];
  return {
    type: 'lines',
    coordinateSystem: 'geo',
    zlevel: 2,
    data: routes.filter(r => r.status === status).map(r => ({ coords: r.coords })),
    lineStyle: {
      color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
        { offset: 0, color: c.c1 }, { offset: 1, color: c.c2 }
      ]),
      width: c.width,
      opacity: c.base,
      curveness: 0.22
    },
    effect: {
      show: true,
      period: c.period,
      trailLength: c.trail,
      symbol: 'circle',
      symbolSize: c.sym,
      color: c.c2,
      constantSpeed: 0
    }
  };
});
```

**设计决策：**
- `curveness: 0.22` — 弧度适中，不像直线也不夸张
- 不用 `shadowBlur` — 多条飞线叠加辉光会糊成雾，改用透明度区分层级
- `constantSpeed: 0` — 让流光速度随弧长自适应，短线不飞太快

---

## 常见问题

| 问题 | 原因 | 解法 |
|------|------|------|
| 地图填不满容器 | `.dv-screen-root` 有 padding，`absolute inset:0` 相对 padding box | 用 `.dv-screen-root--overlay` 清零 padding |
| 省份辉光糊成雾 | `shadowBlur` 35 省叠加 | 去掉 `shadowBlur`，改用区域渐变填充 |
| 飞线颜色硬编码 | 直接写 hex | 用 `getComputedStyle` 读 token |
| 地图加载失败 | 代理或路径问题 | 检查 `fetch` 是否走了系统代理（Windows 上加 `trust_env=False` 等价：前端无此配置，确保路径正确即可） |
