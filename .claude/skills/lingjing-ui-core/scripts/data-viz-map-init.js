/**
 * data-viz-map-init.js — data_viz_screen 场景地图初始化脚本 v1.0.0
 *
 * 提供两条独立的地图落地路径，调用方按部署环境二选一：
 *
 *   A. ECharts geo（推荐，零外网依赖）
 *      - 用 china_provinces.json（GCJ-02）做底图轮廓
 *      - 无需瓦片服务，内网/专线开箱即用
 *      - 适合省级态势、散点标注、飞线动画
 *      → DataVizMap.initEchartsGeo(el, geojson, options)
 *
 *   B. Leaflet 离线瓦片（spec 配方 M1，需自备瓦片服务）
 *      - 适合需要街道级缩放的精细地图
 *      - 依赖离线瓦片服务（100MB+，按项目环境生成，不随 skill 分发）
 *      - 瓦片不可达时地图区域为黑块，调用前必须确认瓦片服务已部署
 *      → DataVizMap.initLeaflet(el, options)
 *
 * 坐标约定：
 *   - china_provinces.json 为 GCJ-02（高德/datav 坐标系）
 *   - 业务点位若来自 GPS（WGS-84），叠加前用 wgs84ToGcj02() 转换
 *   - Leaflet 原生用 [纬度, 经度]；ECharts geo 用 [经度, 纬度]，注意顺序
 *
 * 依赖：
 *   A 路径：echarts.min.js + echarts-theme-lingjing.js（先于本脚本加载）
 *   B 路径：leaflet.js + leaflet.css（本地文件，随 skill scripts/ 分发；当前 skill 未内置，需调用方补入）
 */

(function (global) {
  'use strict';

  // ── WGS-84 → GCJ-02 坐标转换（火星坐标偏移） ──────────────────────────────
  // 业务 GPS 数据（WGS-84）叠加到 GCJ-02 底图前必须转换，否则点位偏移数百米

  var PI = Math.PI;
  var A = 6378245.0;            // 长半轴
  var EE = 0.00669342162296594; // 偏心率平方

  function outOfChina(lng, lat) {
    return (lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271);
  }

  function transformLat(x, y) {
    var ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x));
    ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0;
    ret += (20.0 * Math.sin(y * PI) + 40.0 * Math.sin(y / 3.0 * PI)) * 2.0 / 3.0;
    ret += (160.0 * Math.sin(y / 12.0 * PI) + 320 * Math.sin(y * PI / 30.0)) * 2.0 / 3.0;
    return ret;
  }

  function transformLng(x, y) {
    var ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x));
    ret += (20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0 / 3.0;
    ret += (20.0 * Math.sin(x * PI) + 40.0 * Math.sin(x / 3.0 * PI)) * 2.0 / 3.0;
    ret += (150.0 * Math.sin(x / 12.0 * PI) + 300.0 * Math.sin(x / 30.0 * PI)) * 2.0 / 3.0;
    return ret;
  }

  /**
   * WGS-84 → GCJ-02
   * @param {number} lng 经度（WGS-84）
   * @param {number} lat 纬度（WGS-84）
   * @returns {[number, number]} [经度, 纬度]（GCJ-02）
   */
  function wgs84ToGcj02(lng, lat) {
    if (outOfChina(lng, lat)) return [lng, lat];
    var dLat = transformLat(lng - 105.0, lat - 35.0);
    var dLng = transformLng(lng - 105.0, lat - 35.0);
    var radLat = lat / 180.0 * PI;
    var magic = Math.sin(radLat);
    magic = 1 - EE * magic * magic;
    var sqrtMagic = Math.sqrt(magic);
    dLat = (dLat * 180.0) / ((A * (1 - EE)) / (magic * sqrtMagic) * PI);
    dLng = (dLng * 180.0) / (A / sqrtMagic * Math.cos(radLat) * PI);
    return [lng + dLng, lat + dLat];
  }

  // ── A. ECharts geo 初始化 ─────────────────────────────────────────────────

  /**
   * 用 ECharts geo 渲染省级底图，返回图表实例供调用方追加 scatter/lines series
   * @param {HTMLElement|string} el       容器（建议 .dv-map-container）
   * @param {object}             geojson  china_provinces.json 解析后的对象
   * @param {object}             [opts]   { mapName, series, roam, center, zoom }
   * @returns {echarts.ECharts}
   */
  function initEchartsGeo(el, geojson, opts) {
    opts = opts || {};
    if (typeof echarts === 'undefined') {
      console.error('[DataVizMap] echarts 未加载');
      return null;
    }
    var mapName = opts.mapName || 'china_dv';
    echarts.registerMap(mapName, geojson);

    var node = typeof el === 'string' ? document.querySelector(el) : el;
    // 走 data_viz 主题，与页面 Token 色板一致
    var chart = (global.LingJingChart && global.LingJingChart.init)
      ? global.LingJingChart.init(node, 'data_viz')
      : echarts.init(node);

    var readTokenColor = function (name, fallback) {
      var v = getComputedStyle(document.documentElement).getPropertyValue(name);
      return (v && v.trim()) || fallback;
    };

    var option = {
      geo: {
        map: mapName,
        roam: opts.roam !== undefined ? opts.roam : false,
        center: opts.center,
        zoom: opts.zoom || 1,
        label: { show: false },
        itemStyle: {
          areaColor: readTokenColor('--dv-map-bg', '#060d1a'),
          borderColor: readTokenColor('--dv-map-glow', '#4a9eff'),
          borderWidth: 1
        },
        emphasis: {
          label: { show: false },
          itemStyle: { areaColor: 'rgba(74,158,255,0.18)' }
        }
      },
      series: opts.series || []
    };
    chart.setOption(option);
    return chart;
  }

  // ── B. Leaflet 离线瓦片初始化（spec 配方 M1） ─────────────────────────────

  /**
   * 用 Leaflet 渲染离线瓦片底图
   * @param {HTMLElement|string} el     容器（建议 .dv-map-container）
   * @param {object}             [opts] { tileUrl, center, zoom, minZoom, maxZoom }
   * @returns {L.Map|null}
   *
   * 前置条件：必须已部署离线瓦片服务，tileUrl 形如
   *   '/tiles/{z}/{x}/{y}.png'（项目本地 Nginx 服务）
   * 瓦片不可达时地图为黑块，详见 docs/reference/data-viz-map-recipes.md
   */
  function initLeaflet(el, opts) {
    opts = opts || {};
    if (typeof L === 'undefined') {
      console.error('[DataVizMap] Leaflet (L) 未加载；请先引入本地 leaflet.js + leaflet.css');
      return null;
    }
    if (!opts.tileUrl) {
      console.warn('[DataVizMap] 未提供 tileUrl，地图将无底图（黑块）。请确认离线瓦片服务已部署。');
    }
    var node = typeof el === 'string' ? document.querySelector(el) : el;
    var map = L.map(node, {
      center: opts.center || [35.0, 105.0],   // Leaflet 用 [纬度, 经度]
      zoom: opts.zoom || 4,
      minZoom: opts.minZoom || 3,
      maxZoom: opts.maxZoom || 10,
      zoomControl: opts.zoomControl !== undefined ? opts.zoomControl : false,
      attributionControl: false
    });
    if (opts.tileUrl) {
      L.tileLayer(opts.tileUrl, {
        minZoom: opts.minZoom || 3,
        maxZoom: opts.maxZoom || 10
      }).addTo(map);
    }
    return map;
  }

  // ── 导出 ──────────────────────────────────────────────────────────────────

  global.DataVizMap = {
    wgs84ToGcj02:   wgs84ToGcj02,
    initEchartsGeo: initEchartsGeo,
    initLeaflet:    initLeaflet
  };

}(typeof window !== 'undefined' ? window : this));
