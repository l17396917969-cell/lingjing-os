# 图表配方 — data_viz 场景

> 每个图表 = HTML 容器 + 可粘贴 JS option。
> 颜色从 `LingJingChart.getTokens('data_viz')` 取，禁裸 hex。
> 每个配方自带 try-catch。

## 共通过则

- 初始化：`LingJingChart.init(el, 'data_viz')`，禁止裸 `echarts.init()`
- 颜色：`var T = LingJingChart.getTokens('data_viz');` 后从 `T` 对象取
- try-catch 隔离：每个图表独立包裹
- 容器：`<div class="dv-chart-container" id="chartXxx"></div>`


## gauge 仪表盘

```html
<div class="dv-chart-container" id="chartGauge"></div>
```

```js
try {
  var T = LingJingChart.getTokens('data_viz');
  var chart = LingJingChart.init('#chartGauge', 'data_viz');
  chart.setOption({
    series: [{
      type: 'gauge',
      radius: '85%',
      center: ['50%', '52%'],
      startAngle: 200,
      endAngle: -20,
      min: 0,
      max: 60,
      axisLine: {
        lineStyle: {
          width: 18,
          // 分段颜色：绿→黄→红。阈值用此表达，禁止 markLine
          color: [
            [0.35, T.success || 'rgba(0,229,255, 0.7)'],
            [0.6,  T.warning || 'rgba(255,176,32, 0.7)'],
            [1,    T.danger  || 'rgba(255,77,79, 0.7)']
          ]
        }
      },
      axisTick: { show: false },
      splitLine: { show: false },
      axisLabel: { show: false },
      pointer: { length: '70%', width: 5 },
      detail: {
        formatter: '{value}天',
        offsetCenter: [0, '55%'],
        fontSize: 18,
        color: T.primary || '#00e5ff'
      },
      data: [{ value: 28, name: '周转天数' }]
    }]
  });
} catch(e) { console.error('[data_viz] gauge 失败:', e.message); }
```

> ⚠️ gauge 上**禁止** markLine / markPoint / 任何 xAxis / yAxis 引用。gauge 无笛卡尔坐标系。
> 阈值/警戒线用 `axisLine.lineStyle.color` 分段色表达。
> `progress` 款 gauge（跑道占用率等小图）见下方"progress 款 gauge"。

**模型可修改**：`data[0].value`、`detail.formatter`、`max`、`min`、`name`。
**不可改**：`type`、`startAngle/endAngle`、`axisLine.lineStyle` 分段结构、`pointer`、`axisTick/splitLine/axisLabel`（全部隐藏）。


## line 折线图

```html
<div class="dv-chart-container" id="chartLine"></div>
```

```js
try {
  var T = LingJingChart.getTokens('data_viz');
  var chart = LingJingChart.init('#chartLine', 'data_viz');
  chart.setOption({
    grid: { left: 8, right: 12, top: 16, bottom: 8, containLabel: true },
    xAxis: {
      type: 'category',
      data: ['周一','周二','周三','周四','周五','周六','周日'],
      axisLabel: { color: T.textSecond || 'rgba(255,255,255,0.55)' }
    },
    yAxis: {
      type: 'value',
      axisLabel: { color: T.textSecond || 'rgba(255,255,255,0.55)' },
      splitLine: { lineStyle: { color: 'rgba(255,255,255,0.06)' } }
    },
    series: [{
      type: 'line',
      smooth: true,
      symbol: 'none',
      lineStyle: { color: T.primary || '#00e5ff', width: 2 },
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: (T.primary || '#00e5ff').replace(')', ',0.18)').replace('rgb', 'rgba') },
          { offset: 1, color: 'rgba(0,132,255,0.02)' }
        ])
      },
      data: [1420, 1380, 1560, 1620, 1480, 1550, 1642]
    }]
  });
} catch(e) { console.error('[data_viz] line 失败:', e.message); }
```

> 多系列时 `series` 数组追加条目，每个条目的 `color` 从 `T.series[0]`、`T.series[1]`... 取。
> 需要 `markLine` 时（仅 line/bar）放 series 条目内，不放在 gauge 上。

**模型可修改**：`xAxis.data`、`series[0].data`、`yAxis` 的 `min/max`（可选）、多系列时追加入口。
**不可改**：`type: 'line'`、`smooth`、`symbol: 'none'`、`areaStyle` 渐变结构、`grid`。


## bar 柱状图

```html
<div class="dv-chart-container" id="chartBar"></div>
```

```js
try {
  var T = LingJingChart.getTokens('data_viz');
  var chart = LingJingChart.init('#chartBar', 'data_viz');
  chart.setOption({
    grid: { left: 8, right: 12, top: 12, bottom: 8, containLabel: true },
    xAxis: {
      type: 'category',
      data: ['周一','周二','周三','周四','周五','周六','周日'],
      axisTick: { show: false },
      axisLabel: { color: T.textSecond || 'rgba(255,255,255,0.55)' }
    },
    yAxis: {
      type: 'value',
      axisLabel: { color: T.textSecond || 'rgba(255,255,255,0.55)' },
      splitLine: { lineStyle: { color: 'rgba(255,255,255,0.06)' } }
    },
    series: [{
      type: 'bar',
      barWidth: '55%',
      itemStyle: {
        borderRadius: [2, 2, 0, 0],
        color: T.primary || '#00e5ff'
      },
      data: [120, 200, 150, 80, 70, 110, 130]
    }]
  });
} catch(e) { console.error('[data_viz] bar 失败:', e.message); }
```

> 堆叠柱状图：每个 series 条目加 `stack: 'total'`。
> 多系列时颜色从 `T.series[0]`、`T.series[1]`... 取。

**模型可修改**：`xAxis.data`、`series[0].data`、`yAxis` 的 `min/max`（可选）、`barWidth`（按列数微调）、多系列/堆叠时追加结构。
**不可改**：`type: 'bar'`、`borderRadius`（圆角柱）、`axisTick: { show: false }`、`grid`。


## pie 饼图 / donut 环形图

```html
<div class="dv-chart-container" id="chartPie"></div>
```

```js
try {
  var T = LingJingChart.getTokens('data_viz');
  var chart = LingJingChart.init('#chartPie', 'data_viz');
  chart.setOption({
    tooltip: { trigger: 'item' },
    legend: {
      bottom: 0,
      textStyle: { color: T.textSecond || 'rgba(255,255,255,0.55)', fontSize: 11 }
    },
    series: [{
      type: 'pie',
      radius: ['42%', '66%'],        // donut 环形。全饼改 '70%'
      center: ['50%', '42%'],
      label: { show: false },
      emphasis: {
        label: { show: true, fontSize: 13, fontWeight: 'bold' }
      },
      data: [
        { value: 35, name: '已完成', itemStyle: { color: T.success || '#52c41a' } },
        { value: 28, name: '进行中', itemStyle: { color: T.primary || '#00e5ff' } },
        { value: 22, name: '待确认', itemStyle: { color: T.warning || '#faad14' } },
        { value: 15, name: '已延迟', itemStyle: { color: T.danger  || '#ff4d4f' } }
      ]
    }]
  });
} catch(e) { console.error('[data_viz] pie 失败:', e.message); }
```

> 全饼图：`radius: '70%'`（单值），去掉 `['42%', '66%']` 数组。
> 颜色：每个 data 条目的 `itemStyle.color` 从 `T` 取语义色。

**模型可修改**：`data` 数组（条目数、name、value、color）、`radius`（donut vs 全饼）、`legend` 位置。
**不可改**：`type: 'pie'`、`center`、`label: { show: false }`、`emphasis` 动效。


## progress 款 gauge（小图，跑道/进度型）

```html
<div class="dv-chart-container" id="chartProgress"></div>
```

```js
try {
  var T = LingJingChart.getTokens('data_viz');
  var chart = LingJingChart.init('#chartProgress', 'data_viz');
  chart.setOption({
    series: [{
      type: 'gauge',
      center: ['50%', '55%'],
      radius: '82%',
      startAngle: 210,
      endAngle: -30,
      min: 0,
      max: 100,
      pointer: { show: false },
      progress: {
        show: true,
        overlap: false,
        roundCap: true,
        width: 8,
        itemStyle: { color: T.primary || '#00e5ff' }
      },
      axisLine: {
        lineStyle: { width: 8, color: [[1, 'rgba(255,255,255,0.08)']] }
      },
      axisTick: { show: false },
      splitLine: { show: false },
      axisLabel: { show: false },
      detail: {
        valueAnimation: true,
        fontSize: 16,
        fontWeight: 700,
        offsetCenter: [0, '8%'],
        formatter: '{value}%',
        color: T.primary || '#00e5ff'
      },
      title: {
        offsetCenter: [0, '42%'],
        fontSize: 11,
        color: T.textSecond || 'rgba(255,255,255,0.55)'
      },
      data: [{ value: 72, name: '跑道占用率' }]
    }]
  });
} catch(e) { console.error('[data_viz] progress-gauge 失败:', e.message); }
```

> ⚠️ 同样禁止 markLine / markPoint / xAxis / yAxis。
> 这是 `progress` 款 gauge（环形进度条），与上方标准 gauge（指针款）是两种视觉。

**模型可修改**：`data[0].value`、`data[0].name`、`max`、`min`、`detail.formatter`、`progress.itemStyle.color`。
**不可改**：`type: 'gauge'`、`startAngle/endAngle`、`pointer: { show: false }`、`progress` 结构、`axisTick/splitLine/axisLabel`（全部隐藏）。
