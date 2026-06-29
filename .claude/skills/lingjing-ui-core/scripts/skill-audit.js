#!/usr/bin/env node
/**
 * skill-audit.js  —  灵境UI规范 HTML 审计器 v1.3.0
 *
 * 用途：AI 完成 HTML 生成后，在"完工自检"步骤中强制执行此脚本。
 *       发现 FAIL 项时，AI 禁止输出最终交付结论，必须先修复再重跑。
 *
 * 用法：
 *   node scripts/skill-audit.js <html文件路径> [--scene b_system|website|ue5_overlay|presentation|ai_assistant]
 *   node scripts/skill-audit.js pages/dashboard.html --scene b_system
 *   node scripts/skill-audit.js pages/ai-home.html --scene ai_assistant --task ai_assistant_workspace
 *
 * 输出：
 *   - 控制台：彩色摘要
 *   - audit-report.json：结构化报告（写在 HTML 文件同目录）
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

// ── CLI 参数 ──────────────────────────────────────────────────────────────
const args = process.argv.slice(2);
if (args.length === 0 || args[0] === '--help') {
  console.log('Usage: node scripts/skill-audit.js <html-file> [--scene b_system|website|ue5_overlay|presentation|ai_assistant] [--task <task_id>]');
  process.exit(0);
}

const htmlPath = args[0];
let scene = 'auto';
let taskId = null;
const sceneIdx = args.indexOf('--scene');
if (sceneIdx >= 0 && args[sceneIdx + 1]) scene = args[sceneIdx + 1];
const taskIdx = args.indexOf('--task');
if (taskIdx >= 0 && args[taskIdx + 1]) taskId = args[taskIdx + 1];

if (!fs.existsSync(htmlPath)) {
  console.error('[ERROR] File not found:', htmlPath);
  process.exit(1);
}

const htmlContent = fs.readFileSync(htmlPath, 'utf8');

// ── 加载 class_registry / skill_version ────────────────────────────────────
const SKILL_ROOT = path.resolve(__dirname, '..');
const registryPath = path.join(SKILL_ROOT, 'data/class_registry.json');
if (!fs.existsSync(registryPath)) {
  console.error('[ERROR] class_registry.json not found. Run: node scripts/build-registry.js first.');
  process.exit(1);
}
const registry = JSON.parse(fs.readFileSync(registryPath, 'utf8')).classes;

const skillVersionPath = path.join(SKILL_ROOT, 'skill_version.json');
let skillVersion = null;
if (fs.existsSync(skillVersionPath)) {
  try {
    skillVersion = JSON.parse(fs.readFileSync(skillVersionPath, 'utf8'));
  } catch (e) {
    console.warn('[WARN] Failed to parse skill_version.json, 模板分级审计将被跳过:', e.message);
  }
}

// ── 模板分级索引与策略检查（基于 skill_version.json）───────────────────────────
function normalizePathToSkillRoot(absPath) {
  const rel = path.relative(SKILL_ROOT, path.resolve(absPath));
  // 统一使用正斜杠，确保与 skill_version.json / template_router.json 中路径一致
  return rel.replace(/\\/g, '/');
}

function buildTemplateIndexFromSkillVersion(meta) {
  const index = {};
  if (!meta || !meta.examples) return index;

  const buckets = ['canonical', 'candidate', 'demo', 'blacklist', 'limited'];
  for (const bucket of buckets) {
    const group = meta.examples[bucket];
    if (!group) continue;

    Object.keys(group).forEach(sceneId => {
      const list = group[sceneId];
      if (!Array.isArray(list)) return;
      list.forEach(p => {
        if (!p) return;
        const normalized = p.replace(/^\.\/?/, '').replace(/\\/g, '/');
        if (!index[normalized]) {
          index[normalized] = { categories: new Set(), scenes: new Set() };
        }
        index[normalized].categories.add(bucket);
        index[normalized].scenes.add(sceneId);
      });
    });
  }

  return index;
}

function computeGradeFromCategories(categoriesSet) {
  if (!categoriesSet || categoriesSet.size === 0) return 'unknown';
  if (categoriesSet.has('blacklist')) return 'blacklist';
  if (categoriesSet.has('demo')) return 'demo';
  if (categoriesSet.has('canonical')) return 'canonical';
  if (categoriesSet.has('limited')) return 'limited';
  if (categoriesSet.has('candidate')) return 'candidate';
  return 'unknown';
}

const LIMITED_TEMPLATE_TASKS = {
  'examples/b-system/b-system-production-plan.html': ['b_system_planning'],
  'examples/b-system/b-system-saas.html': ['b_system_operations_workspace'],
  'examples/b-system/b-system-ai-assistant.html': ['ai_assistant_workspace'],
};

function checkTemplatePolicy(htmlFilePath, sceneId, templateIndex, taskId) {
  const abs = path.resolve(htmlFilePath);
  const rel = normalizePathToSkillRoot(abs);
  const entry = templateIndex[rel];
  const issues = [];

  if (!entry) {
    return { policy: null, issues };
  }

  const categoriesSet = entry.categories || new Set();
  const scenesSet = entry.scenes || new Set();
  const categories = Array.from(categoriesSet);
  const scenes = Array.from(scenesSet);
  const grade = computeGradeFromCategories(categoriesSet);

  // 黑名单模板：一旦命中即 ERROR，禁止出现在审计通过路径
  if (categoriesSet.has('blacklist')) {
    issues.push({
      check: 'template_blacklisted',
      severity: 'ERROR',
      detail: [`模板 ${rel} 标记为 blacklist，禁止在任何审计通过路径中使用。`],
    });
  }

  // demo-only 模板：仅作为组件/样式展厅，禁止作为业务交付模板
  if (categoriesSet.has('demo') && !categoriesSet.has('canonical') && !categoriesSet.has('candidate')) {
    issues.push({
      check: 'template_demo_only',
      severity: 'ERROR',
      detail: [`模板 ${rel} 仅标记为 demo 示例，禁止作为业务交付模板使用。`],
    });
  }

  // limited 模板：只允许在登记的 scene 下使用
  if (categoriesSet.has('limited') && sceneId && sceneId !== 'auto' && scenes.length > 0 && !scenes.includes(sceneId)) {
    issues.push({
      check: 'template_scene_mismatch',
      severity: 'ERROR',
      detail: [`模板 ${rel} 标记为 limited，仅允许在场景 ${scenes.join(', ')} 使用；当前审计场景为 ${sceneId}。`],
    });
  }

  const allowedTasks = LIMITED_TEMPLATE_TASKS[rel] || [];
  if (categoriesSet.has('limited') && allowedTasks.length > 0) {
    if (!taskId) {
      issues.push({
        check: 'limited_template_task_unverified',
        severity: 'WARN',
        detail: [`模板 ${rel} 属于 limited，需显式传入允许任务 ${allowedTasks.join(', ')} 之一后才能确认使用合法。`],
      });
    } else if (!allowedTasks.includes(taskId)) {
      issues.push({
        check: 'limited_template_task_mismatch',
        severity: 'ERROR',
        detail: [`模板 ${rel} 只允许任务 ${allowedTasks.join(', ')} 使用；当前任务为 ${taskId}。`],
      });
    }
  }

  const policy = {
    path: rel,
    categories,
    scene: scenes.length === 1 ? scenes[0] : scenes,
    grade,
    allowed_tasks: allowedTasks,
  };

  return { policy, issues };
}

// ── 自动判断场景 ──────────────────────────────────────────────────────────
function detectSceneFromDom(html) {
  // ai_assistant 建立在 b_system 骨架上，必须在 b_system 之前检测
  if (html.includes('message-bubble') || html.includes('tool-call-card') || html.includes('pj-b-ai-')) return 'ai_assistant';
  if (html.includes('b-layout-sidebar') || html.includes('b-sidebar')) return 'b_system';
  if (html.includes('ue5-overlay-root') || html.includes('topbar-hud')) return 'ue5_overlay';
  if (html.includes('dv-screen-root')) return 'data_viz';
  if (html.includes('website-nav') || html.includes('website-hero')) return 'website';
  if (html.includes('presentation-slide')) return 'presentation';
  return 'unknown';
}

const detectedScene = detectSceneFromDom(htmlContent);

if (scene === 'auto') {
  scene = detectedScene;
} else if (detectedScene !== 'unknown' && detectedScene !== scene) {
  // 用户显式传参与 DOM 特征不符，给出警告避免假阳性
  console.warn(`[WARN] --scene=${scene} 与 DOM 特征不符：检测到 "${detectedScene}" 场景的骨架类，但当前以 "${scene}" 规则审计。`);
  console.warn(`       若页面是 ${detectedScene} 场景，请改用: node scripts/skill-audit.js ${htmlPath} --scene ${detectedScene}`);
}

// ── 提取 HTML 中所有 class 值 ─────────────────────────────────────────────
function extractClasses(html) {
  const classes = new Set();
  const re = /class\s*=\s*["']([^"']+)["']/g;
  let m;
  while ((m = re.exec(html)) !== null) {
    m[1].trim().split(/\s+/).forEach(c => { if (c) classes.add(c); });
  }
  return [...classes];
}

// ── 提取 <link href> 和 <script src> 路径 ────────────────────────────────
function extractRefs(html) {
  const refs = [];
  const linkRe = /<link[^>]+href\s*=\s*["']([^"']+)["'][^>]*>/gi;
  const scriptRe = /<script[^>]+src\s*=\s*["']([^"']+)["'][^>]*>/gi;
  let m;
  while ((m = linkRe.exec(html)) !== null) refs.push({ type: 'link', path: m[1] });
  while ((m = scriptRe.exec(html)) !== null) refs.push({ type: 'script', path: m[1] });
  return refs;
}

const OFFICIAL_RESOURCE_SPECS = {
  'lingjing-core-b-system.css': {
    kind: 'style',
    officialPath: path.join(SKILL_ROOT, 'components/dist/lingjing-core-b-system.css'),
    scenes: ['b_system', 'ai_assistant'],
    hintKeywords: ['lingjing-core', 'b-system'],
  },
  'lingjing-core-ue5-overlay.css': {
    kind: 'style',
    officialPath: path.join(SKILL_ROOT, 'components/dist/lingjing-core-ue5-overlay.css'),
    scenes: ['ue5_overlay'],
    hintKeywords: ['lingjing-core', 'ue5', 'overlay'],
  },
  'lingjing-core-website.css': {
    kind: 'style',
    officialPath: path.join(SKILL_ROOT, 'components/dist/lingjing-core-website.css'),
    scenes: ['website'],
    hintKeywords: ['lingjing-core', 'website'],
  },
  'lingjing-core-presentation.css': {
    kind: 'style',
    officialPath: path.join(SKILL_ROOT, 'components/dist/lingjing-core-presentation.css'),
    scenes: ['presentation'],
    hintKeywords: ['lingjing-core', 'presentation'],
  },
  'lingjing-core-data-viz.css': {
    kind: 'style',
    officialPath: path.join(SKILL_ROOT, 'components/dist/lingjing-core-data-viz.css'),
    scenes: ['data_viz'],
    hintKeywords: ['lingjing-core', 'data-viz'],
  },
  'lucide-umd-500.js': {
    kind: 'script',
    officialPath: path.join(SKILL_ROOT, 'scripts/lucide-umd-500.js'),
    hintKeywords: ['lucide'],
  },
  'echarts.min.js': {
    kind: 'script',
    officialPath: path.join(SKILL_ROOT, 'scripts/echarts.min.js'),
    hintKeywords: ['echarts'],
  },
  'echarts-theme-lingjing.js': {
    kind: 'script',
    officialPath: path.join(SKILL_ROOT, 'scripts/echarts-theme-lingjing.js'),
    hintKeywords: ['echarts', 'lingjing'],
  },
};

function normalizeRefPath(refPath) {
  return refPath.split('#')[0].split('?')[0];
}

function sha256File(filePath) {
  return crypto.createHash('sha256').update(fs.readFileSync(filePath)).digest('hex');
}

function inferRequiredOfficialResources(sceneId, html) {
  const required = [];
  if (sceneId === 'b_system' || sceneId === 'ai_assistant') required.push('lingjing-core-b-system.css');
  if (sceneId === 'ue5_overlay') required.push('lingjing-core-ue5-overlay.css');
  if (sceneId === 'data_viz') required.push('lingjing-core-data-viz.css');
  if (sceneId === 'website') required.push('lingjing-core-website.css');
  if (sceneId === 'presentation') required.push('lingjing-core-presentation.css');
  if (/data-lucide\s*=/.test(html)) required.push('lucide-umd-500.js');

  const usesCharts = /\bLingJingChart\s*\.\s*init\s*\(/.test(html)
    || /\becharts\s*\.\s*init\s*\(/.test(html)
    // 图表挂载点要求同时具备 chart* id 与显式高度，避免把 chartTheme 一类主题容器误判为 ECharts DOM
    || /<div[^>]*\bid\s*=\s*["']chart[\w-]*["'][^>]*\bstyle\s*=\s*["'][^"']*height\s*:/i.test(html)
    || /class\s*=\s*["'][^"']*\bb-chart-body\b[^"']*["']/.test(html);
  if (usesCharts) {
    required.push('echarts.min.js');
    required.push('echarts-theme-lingjing.js');
  }

  return Array.from(new Set(required));
}

function checkOfficialResourceSources(refs, htmlFilePath, sceneId, html) {
  const htmlDir = path.dirname(path.resolve(htmlFilePath));
  const localRefs = refs
    .filter(ref => !ref.path.startsWith('http') && !ref.path.startsWith('//') && !ref.path.startsWith('data:'))
    .map(ref => {
      const normalizedPath = normalizeRefPath(ref.path);
      return {
        ...ref,
        normalizedPath,
        basename: path.basename(normalizedPath),
        resolvedPath: path.resolve(htmlDir, normalizedPath),
      };
    });

  const requiredNames = inferRequiredOfficialResources(sceneId, html);
  const verified = [];
  const collisions = [];
  const unverified = [];
  const missingRequired = [];

  const byBasename = new Map();
  localRefs.forEach(ref => {
    if (!byBasename.has(ref.basename)) byBasename.set(ref.basename, []);
    byBasename.get(ref.basename).push(ref);
  });

  Object.entries(OFFICIAL_RESOURCE_SPECS).forEach(([basename, spec]) => {
    const matches = byBasename.get(basename) || [];
    if (!matches.length || !fs.existsSync(spec.officialPath)) return;
    const officialHash = sha256File(spec.officialPath);
    matches.forEach(ref => {
      if (!fs.existsSync(ref.resolvedPath)) return;
      const currentHash = sha256File(ref.resolvedPath);
      if (currentHash === officialHash) {
        verified.push(ref.path);
      } else {
        collisions.push(`${ref.path} 与官方 ${basename} 同名但内容不同。`);
      }
    });
  });

  requiredNames.forEach(requiredName => {
    const spec = OFFICIAL_RESOURCE_SPECS[requiredName];
    const exactRefs = (byBasename.get(requiredName) || []).filter(ref => fs.existsSync(ref.resolvedPath));
    const exactVerified = exactRefs.some(ref => verified.includes(ref.path));
    if (exactVerified) return;

    const nearRefs = localRefs.filter(ref => {
      if (spec.kind === 'style' && ref.type !== 'link') return false;
      if (spec.kind === 'script' && ref.type !== 'script') return false;
      return spec.hintKeywords.some(keyword => ref.basename.toLowerCase().includes(keyword));
    });

    if (nearRefs.length > 0) {
      unverified.push(`${requiredName} 未以官方可验证文件落地；当前仅能确认资源可达，不能确认来源合法。`);
      return;
    }

    missingRequired.push(`${requiredName} 缺失，无法确认官方资源来源。`);
  });

  return {
    required: requiredNames,
    verified,
    collisions,
    unverified,
    missingRequired,
    valid: collisions.length === 0 && unverified.length === 0 && missingRequired.length === 0,
  };
}

// ── 常见错误类名 → 修复建议 ─────────────────────────────────────────────
// 当 unknown_classes 检查报错时，在控制台给出可操作的修复提示
const FIX_HINTS = {
  // b-stat-card 子类猜测错误
  'b-stat-body':    '💡 b-stat-body 不存在。b-stat-card 子类只有：b-stat-header > (b-stat-label + b-stat-icon) + b-stat-value + b-stat-change',
  'b-stat-trend':   '💡 b-stat-trend 不存在。请改用 b-stat-change（可加修饰符 --up / --down / --neutral）',
  'b-stat-sub':     '💡 b-stat-sub 不存在。额外说明文字请放在 b-stat-change 内或 <p> 标签中',
  // 全局筛选相关猜测错误
  'filter-group':   '💡 filter-group 不存在。页面全局筛选栏请使用 search-bar + filter-select 组合，参见 SKILL.md §1.3 b_system 深读入口',
  'filter-label':   '💡 filter-label 不存在。filter-select 的标签直接作为 <option> 的 placeholder，或使用 form-label',
  'filter-separator':'💡 filter-separator 不存在。search-bar 内无需分隔符，直接并排放 filter-select',
  'filter-actions': '💡 filter-actions 不存在。按钮直接放在 search-bar 内或使用 action-buttons',
  // 卡片嵌套猜测错误
  'card-body':           '💡 card-body 不存在。content-card 内直接放内容（search-bar / data-table-container 等），不需要 card-body',
  'content-card-header': '💡 content-card-header 不存在。content-card 内的标题行使用 card-header（含 card-title + 操作按钮），参见 §Recipe 5',
  'content-card-title':  '💡 content-card-title 不存在。卡片标题使用 card-title（放在 card-header 内的 h2/h3 上）',
  'content-card-body':   '💡 content-card-body 不存在。content-card 内容直接放在卡片内，gap 由 content-card 自身的 flex+gap 控制',
  // 顶栏猜测错误
  'b-header-title': '💡 b-header-title 不存在。顶栏标题使用 b-breadcrumb-current 或 b-breadcrumb-item',
  'user-avatar':    '💡 user-avatar 不存在。用户头像按钮使用 btn-icon + Lucide user 图标',
  // 表格分页猜测错误
  'table-pagination':'💡 table-pagination 不存在。分页放在 data-table-container 外，使用原生 HTML 或 pagination 类',
  'pagination-info':'💡 pagination-info 不存在。参考 b-system-composition-recipes.md 的分页实现',
  'pagination-controls':'💡 pagination-controls 不存在。参考 b-system-composition-recipes.md 的分页实现',
  // 进度条猜测
  'progress-bar':   '💡 progress-bar 不存在。请用 b-stat-change--neutral 文字表达进度，或自定义 CSS（须放在 :root 外层 <style> 标签中使用 CSS token）',
  'progress-bar-fill':'💡 progress-bar-fill 不存在。同上',
  'progress-text':  '💡 progress-text 不存在。同上',
  // 表格操作区
  'table-search':   '💡 table-search 不存在。表格上方搜索行使用 search-bar 放在 content-card 内',
  'table-actions':  '💡 table-actions 不存在。新建/导出等按钮使用 action-buttons 放在 content-card > card-header 内',
  // 侧边栏收起修饰符猜测错误
  'b-sidebar--collapsed': '💡 b-sidebar--collapsed 不存在。侧边栏收起请在 JS 中使用 sidebar.classList.add(\'collapsed\')，CSS 选择器为 .b-sidebar.collapsed',
  // 布局容器猜测错误
  'dashboard-container': '💡 dashboard-container 不存在。B端整体布局使用 b-layout-sidebar > b-sidebar + b-main',
  'metric-card':    '💡 metric-card 不存在。KPI指标卡请使用 b-stat-card，见 §Recipe 3',
  'global-filter-bar': '💡 global-filter-bar 不存在。全局筛选栏使用 search-bar + filter-select 组合',
};

// ── CHECK 1: 未知类名 / alias / demo_only / candidate / pj-* 项目前缀 ───────
function checkUnknownClasses(classes) {
  const unknown = [];
  const aliasUsed = [];
  const demoOnly = [];
  const candidateUsed = [];  // candidate 类：已验证业务价值，设计待完善 → WARN
  const projectScoped = [];  // pj-* 项目前缀类：SKILL.md §2.6 允许，级别 WARN

  for (const cls of classes) {
    const entry = registry[cls];
    if (!entry) {
      // Allow BEM modifier suffixes for known bases (e.g. detail-panel--alarm)
      // Also allow BEM element suffixes (e.g. topbar-hud__context-list)
      let base = cls.replace(/--[\w-]+$/, '');
      if (base === cls) base = cls.replace(/__[\w-]+$/, '');
      if (base !== cls && registry[base] && registry[base].type === 'canonical') continue;
      // Allow modifier suffixes for candidate bases
      if (base !== cls && registry[base] && registry[base].type === 'candidate') {
        candidateUsed.push(cls);
        continue;
      }
      // Allow pj-{scene}-* project-scoped classes (§2.6 convention → WARN, not ERROR)
      if (/^pj-[a-z]/.test(cls)) {
        projectScoped.push(cls);
        continue;
      }
      unknown.push(cls);
    } else if (entry.type === 'alias') {
      aliasUsed.push({ class: cls, canonical: entry.canonical });
    } else if (entry.type === 'demo_only') {
      demoOnly.push(cls);
    } else if (entry.type === 'candidate') {
      candidateUsed.push(cls);
    }
  }
  return { unknown, aliasUsed, demoOnly, candidateUsed, projectScoped };
}

// ── CHECK 2: <style> 标签污染 ─────────────────────────────────────────────
function checkStyleTagLeak(html) {
  const styleBlocks = [];
  const re = /<style[^>]*>([\s\S]*?)<\/style>/gi;
  let m;
  while ((m = re.exec(html)) !== null) {
    const content = m[1];
    // Allow only :root variable declarations
    const lines = content.split('\n');
    const nonRootLines = lines.filter(l => {
      const trimmed = l.trim();
      if (!trimmed || trimmed.startsWith('/*') || trimmed.startsWith('*') || trimmed.startsWith('//')) return false;
      if (trimmed.startsWith(':root') || trimmed.startsWith('--') || trimmed === '{' || trimmed === '}') return false;
      // Property lines inside :root are ok
      if (trimmed.match(/^--[\w-]+\s*:/)) return false;
      return trimmed.includes('{') || (trimmed.includes('.') && !trimmed.includes('--'));
    });
    if (nonRootLines.length > 0) {
      styleBlocks.push({ nonRootSelectors: nonRootLines.slice(0, 5) });
    }
  }
  return styleBlocks;
}

// ── CHECK 3: 内联 style 属性 ─────────────────────────────────────────────
// 豁免规则：world-marker 的 top/left/right/bottom/transform 定位属性是
// UE5 世界坐标标注的唯一实现方式，属于规范允许的内联定位，不计入违规。
const INLINE_STYLE_WHITELIST = [
  // world-marker 仅允许位置定位属性（UE5 世界坐标标注唯一实现方式）
  { classPattern: /\bworld-marker\b/, allowedProps: /^(top|left|right|bottom|transform)\s*:/i },
  // chart-placeholder 必须通过 style="height:Npx" 为 ECharts 指定容器高度（UE5 占位用）
  { classPattern: /\bchart-placeholder\b/, allowedProps: /^height\s*:/i },
  // B 端 ECharts 挂载目标：b-chart-body 内的普通 div，id 以 "chart" 开头，只允许 height
  // 规范：<div id="chartXxx" style="height:Npx"> 是唯一合法内联 height 使用场景
  { idPattern: /^chart/i, allowedProps: /^height\s*:/i },
];

function checkInlineStyles(html) {
  // Strip <script>…</script> and <style>…</style> blocks to avoid false positives
  // from HTML strings inside JS/CSS source code
  const stripped = html.replace(/<script[\s\S]*?<\/script>/gi, '')
                       .replace(/<style[\s\S]*?<\/style>/gi, '');
  const violations = [];
  const re = /<([a-zA-Z][^\s>]*)[^>]+\sstyle\s*=\s*["']([^"']+)["'][^>]*>/gi;
  let m;
  while ((m = re.exec(stripped)) !== null) {
    const fullTag = m[0];
    const styleVal = m[2];
    // Allow only CSS variable references (e.g. style="color: var(--primary)")
    // Disallow layout/position/sizing properties
    const badProps = styleVal.match(/(position|top|left|right|bottom|width|height|margin|padding|display|flex|grid|font-size|background|color)\s*:/gi);
    if (!badProps) continue;

    // Check whitelist: if this element matches a whitelist rule and all bad props are allowed
    const classMatch = fullTag.match(/\bclass\s*=\s*["']([^"']*)["']/);
    const elemClasses = classMatch ? classMatch[1] : '';
    const idMatch = fullTag.match(/\bid\s*=\s*["']([^"']*)["']/);
    const elemId = idMatch ? idMatch[1] : '';
    let whitelisted = false;
    for (const rule of INLINE_STYLE_WHITELIST) {
      const ruleMatches = rule.classPattern
        ? rule.classPattern.test(elemClasses)
        : (rule.idPattern ? rule.idPattern.test(elemId) : false);
      if (ruleMatches && badProps.every(p => rule.allowedProps.test(p))) {
        whitelisted = true;
        break;
      }
    }
    if (!whitelisted) {
      violations.push(fullTag.substring(0, 80) + '...');
    }
  }
  return violations;
}

// ── CHECK 4: Demo 修饰类泄漏 ─────────────────────────────────────────────
function checkDemoModifiers(classes) {
  return classes.filter(c => /-(demo|showcase)-/.test(c) || /--demo-[a-z]/.test(c));
}

// ── CHECK 5: 表格溢出保护 ─────────────────────────────────────────────────
function checkTableOverflow(html) {
  const issues = [];
  // Find all data-table usages
  const tableRe = /<table[^>]*class\s*=\s*["'][^"']*data-table[^"']*["'][^>]*>/gi;
  let m;
  while ((m = tableRe.exec(html)) !== null) {
    // Look backwards 500 chars for data-table-container
    const before = html.substring(Math.max(0, m.index - 500), m.index);
    if (!before.includes('data-table-container')) {
      issues.push('table.data-table found without data-table-container wrapper');
    }
  }
  return issues;
}

// ── CHECK 6: 框架层强一致性 ──────────────────────────────────────────────
function checkFrameShell(html, sceneId) {
  if (sceneId === 'b_system') {
    const required = ['b-layout-sidebar', 'b-sidebar', 'b-main', 'b-header', 'b-content'];
    const missing = required.filter(cls => !html.includes(cls));
    return { required: true, missing };
  }
  if (sceneId === 'ai_assistant') {
    // left_ai_dock 可以是 assistant-sidebar（旧实现）或 pj-b-ai-left-dock（Phase 3 重构后的标准实现）
    const hasLeftDock = html.includes('assistant-sidebar') || html.includes('pj-b-ai-left-dock');
    const required = ['ai-workspace', 'message-bubble', 'tool-call-card'];
    const missing = required.filter(cls => !html.includes(cls));
    if (!hasLeftDock) missing.push('left_ai_dock（assistant-sidebar 或 pj-b-ai-left-dock）');
    return { required: true, missing };
  }
  if (sceneId === 'ue5_overlay') {
    const required = ['ue5-overlay-root', 'ue5-overlay-viewport', 'ue5-overlay-safe-area'];
    const missing = required.filter(cls => !html.includes(cls));
    return { required: true, missing };
  }
  if (sceneId === 'data_viz') {
    // 唯一结构约束：dv-screen-root（spec §一）。内部布局自由，不检 DOM 链。
    const required = ['dv-screen-root'];
    const missing = required.filter(cls => !html.includes(cls));
    return { required: true, missing };
  }
  return { required: false };
}

const SELF_CLOSING_TAGS = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr']);
const BANNED_NAV_HREFS = new Set(['', '#', 'javascript:void(0)', 'javascript:;']);

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function findFirstElementOuterHtmlByClass(html, className) {
  const openRe = new RegExp(`<([a-zA-Z][\\w-]*)[^>]*class\\s*=\\s*["'][^"']*\\b${escapeRegExp(className)}\\b[^"']*["'][^>]*>`, 'i');
  const openMatch = openRe.exec(html);
  if (!openMatch) return null;

  const targetTag = openMatch[1].toLowerCase();
  const start = openMatch.index;
  const tagRe = /<\/?([a-zA-Z][\w-]*)\b[^>]*>/g;
  tagRe.lastIndex = start;

  let depth = 0;
  let tagMatch;
  while ((tagMatch = tagRe.exec(html)) !== null) {
    const fullTag = tagMatch[0];
    const tagName = tagMatch[1].toLowerCase();
    if (tagName !== targetTag) continue;
    const isClosing = fullTag.startsWith('</');
    const isSelfClosing = /\/>$/.test(fullTag) || SELF_CLOSING_TAGS.has(tagName);
    if (isClosing) {
      depth -= 1;
      if (depth === 0) {
        return html.slice(start, tagRe.lastIndex);
      }
      continue;
    }
    if (!isSelfClosing) depth += 1;
  }
  return null;
}

function getInnerHtml(outerHtml) {
  if (!outerHtml) return '';
  const openEnd = outerHtml.indexOf('>');
  const closeStart = outerHtml.lastIndexOf('</');
  if (openEnd < 0 || closeStart < 0 || closeStart <= openEnd) return '';
  return outerHtml.slice(openEnd + 1, closeStart);
}

function extractTopLevelElements(innerHtml) {
  const elements = [];
  const tagRe = /<\/?([a-zA-Z][\w-]*)\b[^>]*>/g;
  let depth = 0;
  let start = null;
  let match;

  while ((match = tagRe.exec(innerHtml)) !== null) {
    const fullTag = match[0];
    const tagName = match[1].toLowerCase();
    const isClosing = fullTag.startsWith('</');
    const isSelfClosing = /\/>$/.test(fullTag) || SELF_CLOSING_TAGS.has(tagName);

    if (!isClosing) {
      if (depth === 0) start = match.index;
      if (!isSelfClosing) depth += 1;
      else if (depth === 0 && start != null) {
        elements.push(innerHtml.slice(start, tagRe.lastIndex));
        start = null;
      }
      continue;
    }

    depth -= 1;
    if (depth === 0 && start != null) {
      elements.push(innerHtml.slice(start, tagRe.lastIndex));
      start = null;
    }
  }

  return elements;
}

function getElementInfo(htmlSnippet) {
  const tagMatch = htmlSnippet.match(/^<([a-zA-Z][\w-]*)\b[^>]*>/i);
  const classMatch = htmlSnippet.match(/\bclass\s*=\s*["']([^"']+)["']/i);
  return {
    tagName: tagMatch ? tagMatch[1].toLowerCase() : 'unknown',
    classes: classMatch ? classMatch[1].trim().split(/\s+/).filter(Boolean) : [],
  };
}

function hrefLooksLikeLocalFile(href) {
  if (!href) return false;
  if (href.startsWith('#') || href.startsWith('http') || href.startsWith('//') || href.startsWith('/') || href.startsWith('mailto:') || href.startsWith('tel:')) {
    return false;
  }
  const base = href.split('#')[0].split('?')[0];
  return /\.html?$/i.test(base) || href.startsWith('./') || href.startsWith('../');
}

function checkFormalNavigationClosure(html, sceneId, htmlFilePath) {
  if (sceneId !== 'b_system') {
    return { placeholder: [], missingAnchors: [], missingFiles: [] };
  }

  const selectors = ['b-sidebar-nav-link', 'b-breadcrumb-link'];
  const placeholder = [];
  const missingAnchors = [];
  const missingFiles = [];

  selectors.forEach(className => {
    const linkRe = new RegExp(`<a[^>]*class\\s*=\\s*["'][^"']*\\b${escapeRegExp(className)}\\b[^"']*["'][^>]*>`, 'gi');
    let match;
    while ((match = linkRe.exec(html)) !== null) {
      const tag = match[0];
      const hrefMatch = tag.match(/\bhref\s*=\s*["']([^"']*)["']/i);
      if (!hrefMatch) continue;
      const href = hrefMatch[1].trim();
      const normalizedHref = href.toLowerCase();
      if (BANNED_NAV_HREFS.has(normalizedHref)) {
        placeholder.push(`${className} -> ${href || '(empty href)'}`);
        continue;
      }
      if (href.startsWith('#')) {
        const targetId = href.slice(1);
        if (!targetId || !new RegExp(`\\bid=["']${escapeRegExp(targetId)}["']`).test(html)) {
          missingAnchors.push(`${className} -> ${href}`);
        }
        continue;
      }
      if (hrefLooksLikeLocalFile(href)) {
        const localTarget = href.split('#')[0].split('?')[0];
        const resolved = path.resolve(path.dirname(path.resolve(htmlFilePath)), localTarget);
        if (!fs.existsSync(resolved)) {
          missingFiles.push(`${className} -> ${href}`);
        }
      }
    }
  });

  return { placeholder, missingAnchors, missingFiles };
}

function summarizeBSystemNavigation(html, sceneId) {
  if (sceneId !== 'b_system') {
    return { implementedPageCount: 'N/A', futurePageCount: 'N/A' };
  }

  const sidebarNavOuter = findFirstElementOuterHtmlByClass(html, 'b-sidebar-nav') || html;
  const navItemRe = /<(a|span)[^>]*class\s*=\s*["'][^"']*\bb-sidebar-nav-link\b[^"']*["'][^>]*>/gi;
  const implementedTargets = new Set();
  let futurePageCount = 0;
  let match;

  while ((match = navItemRe.exec(sidebarNavOuter)) !== null) {
    const tag = match[0];
    const classAttrMatch = tag.match(/\bclass\s*=\s*["']([^"']+)["']/i);
    const classNames = classAttrMatch ? classAttrMatch[1].trim().split(/\s+/) : [];
    const isDisabled = classNames.includes('disabled') || /\baria-disabled\s*=\s*["']true["']/i.test(tag) || tag.startsWith('<span');
    if (isDisabled) {
      futurePageCount += 1;
      continue;
    }

    const hrefMatch = tag.match(/\bhref\s*=\s*["']([^"']*)["']/i);
    if (!hrefMatch) continue;
    const href = hrefMatch[1].trim();
    const normalizedHref = href.toLowerCase();
    if (BANNED_NAV_HREFS.has(normalizedHref)) continue;
    implementedTargets.add(href.split('#')[0].split('?')[0] || href);
  }

  return { implementedPageCount: implementedTargets.size, futurePageCount };
}

function checkBSystemSectionRhythm(html, sceneId) {
  if (sceneId !== 'b_system') return [];
  const bContentOuter = findFirstElementOuterHtmlByClass(html, 'b-content');
  if (!bContentOuter) return [];

  const allowedDirectClasses = new Set(['page-title', 'page-subtitle', 'stats-grid', 'charts-grid', 'content-card', 'advanced-data-table', 'grid-cols-2', 'grid-master-detail']);
  const forbiddenDirectClasses = new Set(['search-bar', 'filter-bar', 'filter-panel', 'data-table-container']);
  const issues = [];
  const topLevelElements = extractTopLevelElements(getInnerHtml(bContentOuter));

  topLevelElements.forEach(elementHtml => {
    const info = getElementInfo(elementHtml);
    if (!info.classes.length) {
      issues.push(`.b-content 直接子节点必须使用官方一级板块壳；检测到 <${info.tagName}> 未声明 class。`);
      return;
    }

    const forbiddenClass = info.classes.find(cls => forbiddenDirectClasses.has(cls));
    if (forbiddenClass) {
      issues.push(`.b-content 直接子节点不得使用 ${forbiddenClass}；它只能作为一级板块内部结构。`);
      return;
    }

    const isAllowed = info.classes.some(cls => allowedDirectClasses.has(cls));
    if (!isAllowed) {
      issues.push(`.b-content 直接子节点必须使用官方一级板块壳；检测到 <${info.tagName}> class="${info.classes.join(' ')}"。`);
      return;
    }

    if (info.classes.includes('grid-cols-2')) {
      const gridChildren = extractTopLevelElements(getInnerHtml(elementHtml));
      const invalidChild = gridChildren.find(childHtml => {
        const childInfo = getElementInfo(childHtml);
        return childInfo.classes.length > 0 && !childInfo.classes.includes('content-card');
      });
      if (invalidChild) {
        issues.push('`grid-cols-2` 作为 `.b-content` 一级板块时，其直接子项应以 `content-card` 为主。');
      }
    }
  });

  return issues;
}

function checkBSystemNestedPrimaryCards(html, sceneId) {
  if (sceneId !== 'b_system') return [];
  const bContentOuter = findFirstElementOuterHtmlByClass(html, 'b-content');
  if (!bContentOuter) return [];

  const primaryCardClasses = new Set(['content-card', 'b-chart-card', 'chart-card']);
  const issues = [];

  function walk(elementHtml, parentPrimaryChain) {
    const info = getElementInfo(elementHtml);
    if (info.tagName === 'unknown') return;

    const currentPrimaryClasses = info.classes.filter(cls => primaryCardClasses.has(cls));
    const hasPrimaryCardClass = currentPrimaryClasses.length > 0;
    const currentChain = hasPrimaryCardClass
      ? parentPrimaryChain.concat(currentPrimaryClasses[0])
      : parentPrimaryChain;

    if (hasPrimaryCardClass && parentPrimaryChain.length > 0) {
      const hasSurfaceMarker = /\bdata-surface\s*=\s*["'][^"']+["']/i.test(elementHtml);
      if (!hasSurfaceMarker) {
        const parentPrimary = parentPrimaryChain[parentPrimaryChain.length - 1];
        issues.push(
          `检测到嵌套一级卡片：${currentPrimaryClasses[0]} 出现在 ${parentPrimary} 内部，但未显式声明 data-surface。B 端内部继续分区时，必须降级为二级分区卡（如 <div class="${currentPrimaryClasses[0]}" data-surface="subtle">）。`
        );
      }
    }

    extractTopLevelElements(getInnerHtml(elementHtml)).forEach(childHtml => {
      walk(childHtml, currentChain);
    });
  }

  extractTopLevelElements(getInnerHtml(bContentOuter)).forEach(elementHtml => {
    walk(elementHtml, []);
  });

  return issues;
}

function checkUe5OverlayThemeContract(html, sceneId) {
  if (sceneId !== 'ue5_overlay') return [];
  const htmlTagMatch = html.match(/<html\b[^>]*>/i);
  if (!htmlTagMatch) return ['scene = ue5_overlay 的页面缺少 `<html>` 根标签，无法确认主题契约。'];

  const themeMatch = htmlTagMatch[0].match(/\bdata-theme\s*=\s*["']([^"']+)["']/i);
  if (!themeMatch) {
    return ['scene = ue5_overlay 的页面必须在 `<html>` 上显式声明 `data-theme="dark"` 或 `data-theme="light"`；UE5 Overlay 的主题是正式能力，禁止省略主题声明。'];
  }

  const themeValue = themeMatch[1].trim().toLowerCase();
  if (themeValue !== 'dark' && themeValue !== 'light') {
    return [`scene = ue5_overlay 的页面检测到不受支持的 data-theme="${themeMatch[1]}"。当前仅允许 \`dark\` 或 \`light\`。`];
  }

  return [];
}

// ── CHECK 6.n: UE5 safe-area 模式契约 ─────────────────────────────────────
// 有 topbar-hud 的页面，safe-area 必须显式挂对应模式类；
// 无 topbar-hud 的页面，safe-area 不应挂 HUD 相关模式类。
function checkUe5SafeAreaModeContract(html, sceneId) {
  if (sceneId !== 'ue5_overlay') return [];
  const hasTopbarHud = /class\s*=\s*["'][^"']*\btopbar-hud\b[^"']*["']/.test(html);
  const safeAreaClassMatch = html.match(/class\s*=\s*["']([^"']*ue5-overlay-safe-area[^"']*)["']/i);
  const safeAreaClasses = safeAreaClassMatch ? safeAreaClassMatch[1] : '';
  const hudModeClasses = ['--with-hud', '--quality', '--context-locked'];
  const hasHudMode = hudModeClasses.some(m => safeAreaClasses.includes(m));

  if (hasTopbarHud && !hasHudMode) {
    return [
      '页面包含 topbar-hud 但 ue5-overlay-safe-area 未挂 HUD 模式类。带顶部 HUD 的页面必须声明 safe-area 模式：--with-hud（Mode 1/2）、--quality（Mode 2 质量追踪）或 --context-locked（Mode 3）。否则 safe-area 不会预留 HUD 轨道，布局会错位。'
    ];
  }
  if (!hasTopbarHud && hasHudMode) {
    return [
      '页面不包含 topbar-hud 但 ue5-overlay-safe-area 挂了 HUD 模式类（' + hudModeClasses.filter(m => safeAreaClasses.includes(m)).join('、') + '）。无 HUD 的极简页应使用基础 safe-area 类，不应挂 HUD 模式。'
    ];
  }
  return [];
}

// ── CHECK 6.o: UE5 模板层 gap 单值契约 ─────────────────────────────────────
// UE5 模板层一级布局 gap 必须使用单值，禁止写 "gap: Npx Mpx" 双值。
function checkUe5TemplateGapContract(html, sceneId) {
  if (sceneId !== 'ue5_overlay') return [];
  const styleBlocks = html.match(/<style\b[^>]*>[\s\S]*?<\/style>/gi) || [];
  const violations = [];
  for (const block of styleBlocks) {
    const gapMatches = block.match(/^\s*gap\s*:\s*\d+px\s+\d+px\s*;?\s*$/gm);
    if (gapMatches) {
      for (const m of gapMatches) {
        violations.push('UE5 模板层检测到双值 gap（' + m.trim() + '），模板层 gap 必须使用单值（如 gap: 16px）；纵向与横向间距应相同，由 --ue5-overlay-layout-gap 统一控制。');
      }
    }
  }
  return violations;
}

// ── CHECK 6.b: list → advanced_list 升级 Guard（左侧筛选面板）──────────────
// Phase 1 约束：当页面属于 b_system 场景时，默认视为 list / dashboard 壳，
// 如检测到典型高级筛选面板结构（filter-panel / advanced-data-table-side 等），
// 视为违反 “普通列表误升为高级筛选列表” Guard，由审计直接给出 ERROR。
// （后续若引入正式的 b_system_advanced_list 模板，可在此处增加白名单。）
function checkBSystemListGuard(html, sceneId, taskId) {
  if (sceneId !== 'b_system') return [];
  // 当任务显式命中允许使用左侧面板的页型时，不在此处拦截
  if (['b_system_advanced_list', 'b_system_planning', 'b_system_operations_workspace'].includes(taskId)) return [];
  const hasFilterPanel = html.includes('filter-panel');
  const hasAdvancedSide = html.includes('advanced-data-table-side') || html.includes('advanced-data-table');
  if (!hasFilterPanel && !hasAdvancedSide) return [];
  return [
    '检测到类似高级筛选面板结构（filter-panel / advanced-data-table-side / advanced-data-table 等）。Phase 1 中，除显式任务 id 为 b_system_advanced_list 外，默认禁止在 list 场景自动生成左侧筛选面板，请改用列表页 + 顶部 search-bar。'
  ];
}

// 新 Guard：高级筛选列表任务但缺少高级壳
function checkBSystemAdvancedListShell(html, sceneId, taskId) {
  if (sceneId !== 'b_system') return [];
  if (taskId !== 'b_system_advanced_list') return [];
  const hasAdvancedRootClass = /class\s*=\s*["'][^"']*advanced-data-table[^"']*["']/.test(html);
  const hasFilterPanelClass = /class\s*=\s*["'][^"']*filter-panel[^"']*["']/.test(html)
    || /class\s*=\s*["'][^"']*advanced-data-table-side[^"']*["']/.test(html);
  if (hasAdvancedRootClass && hasFilterPanelClass) return [];
  return [
    '任务 id = b_system_advanced_list，但页面中未检测到典型高级筛选列表壳（advanced-data-table + filter-panel / advanced-data-table-side）。请确认是否应降级为普通 list，或补齐左侧高级筛选面板结构。'
  ];
}

// 新 Guard：b_system_detail 误混入 Dashboard 壳
function checkBSystemDetailGuard(html, sceneId, taskId) {
  if (sceneId !== 'b_system') return [];
  if (taskId !== 'b_system_detail') return [];
  const hasStatsGrid = html.includes('stats-grid');
  const hasChartsGrid = html.includes('charts-grid');
  if (!hasStatsGrid && !hasChartsGrid) return [];
  return [
    '任务 id = b_system_detail，但页面中检测到 stats-grid / charts-grid 等仪表盘壳。详情页应以单实体信息为主，不应在顶部堆叠 Dashboard KPI 网格；建议拆分为 dashboard + detail 或调整任务类型。'
  ];
}

function checkBSystemPlanningGuard(html, sceneId, taskId) {
  if (sceneId !== 'b_system') return [];
  if (taskId !== 'b_system_planning') return [];

  const issues = [];
  const bContentOuter = findFirstElementOuterHtmlByClass(html, 'b-content');
  if (!bContentOuter) return issues;

  const topLevelElements = extractTopLevelElements(getInnerHtml(bContentOuter));
  const topLevelInfos = topLevelElements.map(getElementInfo);
  const hasAdvancedShell = topLevelInfos.some(info => info.classes.includes('advanced-data-table'));
  const hasTopLevelDashboardShell = topLevelInfos.some(info => info.classes.includes('stats-grid') || info.classes.includes('charts-grid'));

  if (!hasAdvancedShell) {
    issues.push('任务 id = b_system_planning，但 `.b-content` 下未检测到 `advanced-data-table` 一级主壳。当前 planning 规范应以计划主表区 + 上下文侧区的高级主壳承载计划主链，而不是退化为普通 list / detail / dashboard。');
  }
  if (hasTopLevelDashboardShell) {
    issues.push('任务 id = b_system_planning，但 `.b-content` 一级主体壳检测到 `stats-grid / charts-grid`。planning 可以包含辅助指标，但首页一级主链不能退化为 dashboard 大盘。');
  }

  return issues;
}

function checkBSystemOperationsWorkspaceGuard(html, sceneId, taskId) {
  if (sceneId !== 'b_system') return [];
  if (taskId !== 'b_system_operations_workspace') return [];

  const issues = [];
  const bContentOuter = findFirstElementOuterHtmlByClass(html, 'b-content');
  if (!bContentOuter) return issues;

  const topLevelElements = extractTopLevelElements(getInnerHtml(bContentOuter));
  const topLevelInfos = topLevelElements
    .map(getElementInfo)
    .filter(info => !info.classes.includes('page-title') && !info.classes.includes('page-subtitle'));

  const hasTopLevelDashboardShell = topLevelInfos.some(info => info.classes.includes('stats-grid') || info.classes.includes('charts-grid'));
  const hasParallelWorkstreamShell = topLevelInfos.some(info => info.classes.includes('grid-cols-2') || info.classes.includes('grid-master-detail'));

  if (hasTopLevelDashboardShell) {
    issues.push('任务 id = b_system_operations_workspace，但 `.b-content` 一级主体壳检测到 `stats-grid / charts-grid`。workspace 首屏不应退化为 KPI 大盘；若主视觉是总览看板，应改判为 dashboard。');
  }
  if (!hasParallelWorkstreamShell) {
    issues.push('任务 id = b_system_operations_workspace，但未检测到 `grid-cols-2 / grid-master-detail` 并列作业流主壳。workspace 需要显式承载多个并列作业区，而不是普通卡片堆叠。');
  }
  if (topLevelInfos.length < 3) {
    issues.push('任务 id = b_system_operations_workspace，但 `.b-content` 一级主体块少于 3 段。当前 workspace 规范至少应能识别出共享上下文区、并列作业流主区、联动动作区三段主链。');
  }

  return issues;
}

function checkAiAssistantWorkspaceGuard(html, sceneId, taskId) {
  if (sceneId !== 'ai_assistant') return [];
  if (taskId && taskId !== 'ai_assistant_workspace') return [];

  const issues = [];

  // ── 母体错位检查（Phase 2 新增）────────────────────────────────────────
  // 检查 ai-workspace 是否被降级为 b-content 的子节点（框架母体错位）
  const bContentOuter = findFirstElementOuterHtmlByClass(html, 'b-content');
  if (bContentOuter && bContentOuter.includes('ai-workspace')) {
    issues.push('[ERROR] 框架母体错位：ai-workspace 被实现为 b-content 的子节点。assistant_workspace 的框架层主壳是 ai-workspace，不是 b-layout-sidebar/b-main/b-content；ai-workspace 不得出现在 b-content 内部，应作为页面顶层结构。');
  }

  // 检查顶部 b-header 是否承担了首页主视觉（存在 page-title 或明显标题结构在 b-header 中）
  const bHeaderOuter = findFirstElementOuterHtmlByClass(html, 'b-header');
  if (bHeaderOuter) {
    const headerHasPageTitle = /class\s*=\s*[“'][^”']*\bpage-title\b[^”']*[“']/.test(bHeaderOuter);
    const headerHasH1 = /<h1\b/i.test(bHeaderOuter);
    if (headerHasPageTitle || headerHasH1) {
      issues.push('[WARN] 顶部 b-header 中检测到 page-title 或 <h1>，b-header 在 assistant_workspace 中只应承载轻量系统状态（时间、在线状态、主题切换、用户名），不应承担首页主视觉与主任务入口。');
    }
  }

  // 检查右侧业务区是否能独立成立为 dashboard（含独立的 page-title + stats-grid/charts-grid）
  // 通过找 ai-workspace 的非 left_ai_dock 子节点，检查其内部是否有 page-title + 大盘壳
  const aiWorkspaceOuter = findFirstElementOuterHtmlByClass(html, 'ai-workspace');
  if (aiWorkspaceOuter) {
    const topLevelElements = extractTopLevelElements(getInnerHtml(aiWorkspaceOuter));
    const topLevelInfos = topLevelElements.map(getElementInfo);
    const isLeftDock = (info) => info.classes.includes('assistant-sidebar') || info.classes.includes('pj-b-ai-left-dock');
    const rightContextElements = topLevelInfos.filter(info => !isLeftDock(info));
    rightContextElements.forEach(el => {
      const elHtml = topLevelElements[topLevelInfos.indexOf(el)] || '';
      const hasPageTitle = /class\s*=\s*[“'][^”']*\bpage-title\b[^”']*[“']/.test(elHtml);
      const hasStatsGrid = /class\s*=\s*[“'][^”']*\bstats-grid\b[^”']*[“']/.test(elHtml);
      const hasChartsGrid = /class\s*=\s*[“'][^”']*\bcharts-grid\b[^”']*[“']/.test(elHtml);
      const hasBHeader = /class\s*=\s*[“'][^”']*\bb-header\b[^”']*[“']/.test(elHtml);
      if ((hasPageTitle || hasBHeader) && (hasStatsGrid || hasChartsGrid)) {
        issues.push('[WARN] 右侧业务支撑区内检测到 page-title/b-header + stats-grid/charts-grid 的组合。去掉左侧 AI 区后，右侧区域可能独立成立为普通后台首页。右侧区域应为 AI 主链的证据支撑，不得具备独立成立为完整 dashboard 的能力。');
      }
    });
  }

  // ── 以下为原有检查逻辑 ─────────────────────────────────────────────────
  if (!aiWorkspaceOuter) return issues;

  const aiWorkspaceIndex = html.indexOf(aiWorkspaceOuter);
  const beforeAiWorkspace = aiWorkspaceIndex >= 0 ? html.slice(0, aiWorkspaceIndex) : '';
  const hasDashboardBeforeAi = /class\s*=\s*[“'][^”']*\bstats-grid\b[^”']*[“']/.test(beforeAiWorkspace)
    || /class\s*=\s*[“'][^”']*\bcharts-grid\b[^”']*[“']/.test(beforeAiWorkspace);
  const hasTopContentCardBeforeAi = /class\s*=\s*[“'][^”']*\bcontent-card\b[^”']*[“']/.test(beforeAiWorkspace);

  if (hasDashboardBeforeAi) {
    issues.push('scene = ai_assistant 的页面在 ai-workspace 之前检测到 stats-grid / charts-grid。assistant_workspace 的首屏主链必须先进入 AI 协作，禁止先呈现 dashboard 总览。');
  }
  if (hasTopContentCardBeforeAi) {
    issues.push('scene = ai_assistant 的页面在 ai-workspace 之前检测到 content-card 顶部总览卡片。assistant_workspace 不应以全局信息卡片作为首屏主入口，请改为轻系统状态层或移入右侧业务支撑区。');
  }

  const topLevelElements = extractTopLevelElements(getInnerHtml(aiWorkspaceOuter));
  const topLevelInfos = topLevelElements.map(getElementInfo);
  const hasAssistantSidebar = topLevelInfos.some(info => info.classes.includes('assistant-sidebar') || info.classes.includes('pj-b-ai-left-dock'));
  if (!hasAssistantSidebar) {
    issues.push('scene = ai_assistant 的 ai-workspace 中未检测到 left_ai_dock（assistant-sidebar 或 pj-b-ai-left-dock）。左侧固定 AI 助手区（left_ai_dock）是 assistant_workspace 的一级核心区。');
    return issues;
  }

  const firstTopLevel = topLevelInfos[0];
  if (!firstTopLevel || (!firstTopLevel.classes.includes('assistant-sidebar') && !firstTopLevel.classes.includes('pj-b-ai-left-dock'))) {
    issues.push('scene = ai_assistant 的 ai-workspace 首个一级子区必须是 left_ai_dock（assistant-sidebar 或 pj-b-ai-left-dock，左侧固定 AI 助手区）；当前首屏主入口未先落在 AI 区。');
  }

  const isLeftDock2 = (info) => info.classes.includes('assistant-sidebar') || info.classes.includes('pj-b-ai-left-dock');
  const nonSidebarInfos = topLevelInfos.filter(info => !isLeftDock2(info));
  if (nonSidebarInfos.length === 0) {
    issues.push('scene = ai_assistant 的 ai-workspace 缺少右侧业务支撑区（right_business_context）。assistant_workspace 需要”left_ai_dock + right_business_context”双区骨架。');
  }

  const dashboardSibling = topLevelInfos.find(info => info.classes.includes('stats-grid') || info.classes.includes('charts-grid'));
  if (dashboardSibling) {
    issues.push('scene = ai_assistant 的 ai-workspace 直接子节点中检测到 stats-grid / charts-grid。AI 区不得与图表、列表、指标卡以同级栅格均分排布，请将这些内容收敛到右侧业务支撑区内部。');
  }

  const assistantSidebarOuter = findFirstElementOuterHtmlByClass(aiWorkspaceOuter, 'assistant-sidebar') ||
                                findFirstElementOuterHtmlByClass(aiWorkspaceOuter, 'pj-b-ai-left-dock');
  if (assistantSidebarOuter) {
    const assistantChildren = extractTopLevelElements(getInnerHtml(assistantSidebarOuter)).map(getElementInfo);
    if (assistantChildren.length > 0 && assistantChildren.every(info => info.classes.includes('content-card'))) {
      issues.push('scene = ai_assistant 的 left_ai_dock（assistant-sidebar / pj-b-ai-left-dock）直接子区全部为 content-card。左侧 AI 区不应退化为普通卡片堆叠，请保持持续对话工作台形态（须含 message-bubble / tool-call-card / 输入区）。');
    }
  }

  return issues;
}

// ── CHECK 6.c: UE5 Mode 2 Guard（禁止 Dock / 双侧固定面板）───────────────
// 通过文件路径粗略推断 layout_mode：
//   · 包含 "ue5_overlay_quality_tracking" 视为 Mode 2
//   · 包含 "ue5_overlay_data_viz" 视为 Mode 3（数据可视化导向的 HUD+alert-center+可选detail-panel）
//   · 包含 "ue5_overlay_dashboard"（且非 sidepanel_dock / digital_twin / data_viz）视为 Mode 3
//   · 包含 "ue5_overlay_sidepanel_dock_layout" 视为 Mode 5
function detectUe5LayoutModeFromPath(htmlFilePath) {
  const rel = normalizePathToSkillRoot(htmlFilePath);
  if (/ue5_overlay_quality_tracking/.test(rel)) return 2;
  if (/ue5_overlay_data_viz/.test(rel)) return 3;
  if (/ue5_overlay_sidepanel_dock_layout/.test(rel)) return 5;
  if (/ue5_overlay_dashboard/.test(rel) && !/digital_twin_overlay_dashboard/.test(rel) && !/sidepanel/.test(rel)) return 3;
  return null;
}

function getFirstClassAttrByClass(html, className) {
  const re = new RegExp(`<([a-zA-Z][\\w-]*)[^>]*class\\s*=\\s*["']([^"']*\\b${escapeRegExp(className)}\\b[^"']*)["'][^>]*>`, 'i');
  const match = re.exec(html);
  return match ? match[2].trim() : null;
}

function parseClassSet(classAttr) {
  return new Set((classAttr || '').split(/\s+/).filter(Boolean));
}



function checkUe5Mode2Guard(html, sceneId, htmlFilePath) {
  if (sceneId !== 'ue5_overlay') return [];
  const mode = detectUe5LayoutModeFromPath(htmlFilePath);
  if (mode !== 2) return [];
  const hasDockClass = /class\s*=\s*["'][^"']*ue5-overlay-bottom-dock[^"']*["']/.test(html)
    || /class\s*=\s*["'][^"']*ue5-overlay-dock[^"']*["']/.test(html);
  const hasDoublePinnedPanels = html.includes('pj-ue5-layout-left') && html.includes('pj-ue5-layout-right');
  const violations = [];
  if (hasDockClass) {
    violations.push('layout_mode = 2 的质量追踪页面中检测到 Dock 结构（ue5-overlay-bottom-dock / ue5-overlay-dock），Dock 属于 Mode 5 / 驾驶舱布局特征，违反 Mode 2 Guard：Mode 2 禁止引入 Dock。');
  }
  if (hasDoublePinnedPanels) {
    violations.push('layout_mode = 2 的页面中同时检测到 pj-ue5-layout-left 与 pj-ue5-layout-right 等双侧固定面板标记，这属于 Mode 5 布局特征，违反 Mode 2 Guard。');
  }
  return violations;
}

function checkUe5Mode3Guard(html, sceneId, htmlFilePath) {
  if (sceneId !== 'ue5_overlay') return [];
  const mode = detectUe5LayoutModeFromPath(htmlFilePath);
  if (mode !== 3) return [];
  // Mode 3 的唯一硬拦截：Dock / 双侧固定面板属于 Mode 5 驾驶舱特征
  const hasDockClass = html.includes('ue5-overlay-bottom-dock') || html.includes('ue5-overlay-dock');
  const hasDoublePinnedPanels = html.includes('pj-ue5-layout-left') && html.includes('pj-ue5-layout-right');
  const violations = [];
  if (hasDockClass || hasDoublePinnedPanels) {
    violations.push('layout_mode = 3 的页面中检测到 Dock 或双侧固定面板结构（ue5-overlay-bottom-dock / ue5-overlay-dock / pj-ue5-layout-left + pj-ue5-layout-right），这些属于 Mode 5 / 驾驶舱布局特征，违反 Mode 3 Guard：Mode 3 不应升级为完整驾驶舱。');
  }
  return violations;
}

// ── CHECK 6.g: UE5 system-bar 存在性检查 ────────────────────────────────
// UE5 overlay 框架中仅有 .ue5-overlay-system-bar（顶部导航栏）是强制存在的。
// HUD / alert-center / detail-panel / world-marker / 底部 dock 等均为按需可选组件。
// 本规则不做 Mode 区分——所有 UE5 页面都必须有 system-bar。
function checkUe5SystemBarMissing(html, sceneId) {
  if (sceneId !== 'ue5_overlay') return [];
  const hasSystemBar = /class\s*=\s*["'][^"']*ue5-overlay-system-bar[^"']*["']/.test(html);
  if (!hasSystemBar) {
    return ['UE5 overlay 页面必须包含 .ue5-overlay-system-bar（顶部导航栏）。system-bar 是唯一强制结构元素，HUD / 面板 / 标注层按需加入。'];
  }
  return [];
}

// ── CHECK 6.n: UE5 紧急横幅独立存在拦截 ──────────────────────────────────
// ue5-critical-banner（Mode 4）不是独立页型，必须叠加在已有 system-bar 的页面上。
function checkUe5BannerWithoutShell(html, sceneId) {
  if (sceneId !== 'ue5_overlay') return [];
  const hasCriticalBanner = /class\s*=\s*["'][^"']*ue5-critical-banner[^"']*["']/.test(html);
  if (!hasCriticalBanner) return [];
  const hasSystemBar = /class\s*=\s*["'][^"']*ue5-overlay-system-bar[^"']*["']/.test(html);
  if (!hasSystemBar) {
    return ['页面中检测到 ue5-critical-banner（紧急横幅叠加），但未检测到 ue5-overlay-system-bar（顶部导航栏）。Mode 4 不是独立页型，必须叠加在已有的 UE5 页面之上。请先补齐 system-bar。'];
  }
  return [];
}

// ── CHECK 6.o: UE5 HUD 变体与 safe-area 变体配对检查 ──────────────────────
// 若页面使用了带修饰的 HUD，其 safe-area 必须使用配对变体。
// 纯 topbar-hud 对纯 safe-area 不报错（默认兼容）。
function checkUe5HudSafeAreaPairing(html, sceneId) {
  if (sceneId !== 'ue5_overlay') return [];
  const violations = [];

  const hudContextLocked = /class\s*=\s*["'][^"']*topbar-hud--context-locked[^"']*["']/.test(html);
  const hudQuality = /class\s*=\s*["'][^"']*topbar-hud--quality[^"']*["']/.test(html);

  const safeAreaContextLocked = /class\s*=\s*["'][^"']*ue5-overlay-safe-area--context-locked[^"']*["']/.test(html);
  const safeAreaQuality = /class\s*=\s*["'][^"']*ue5-overlay-safe-area--quality[^"']*["']/.test(html);

  if (hudContextLocked && !safeAreaContextLocked) {
    violations.push('HUD 使用了 topbar-hud--context-locked 变体，但 safe-area 未配对 ue5-overlay-safe-area--context-locked。排版将错乱——请成对使用。');
  }
  if (hudQuality && !safeAreaQuality) {
    violations.push('HUD 使用了 topbar-hud--quality 变体，但 safe-area 未配对 ue5-overlay-safe-area--quality。排版将错乱——请成对使用。');
  }
  if (safeAreaContextLocked && !hudContextLocked) {
    violations.push('safe-area 使用了 ue5-overlay-safe-area--context-locked 变体，但 HUD 未配对 topbar-hud--context-locked。排版将错乱——请成对使用。');
  }

  return violations;
}

// ── CHECK 6.p: UE5 HUD --with-sidepanel 但无 detail-panel ─────────────────
// HUD 声明了为侧面板让位，但页面没有 detail-panel 组件。这不是硬错误，但可能是遗漏。
function checkUe5HudSidepanelWithoutPanel(html, sceneId) {
  if (sceneId !== 'ue5_overlay') return [];
  const violations = [];
  const hudWithSidepanel = /class\s*=\s*["'][^"']*topbar-hud--with-sidepanel[^"']*["']/.test(html);
  if (!hudWithSidepanel) return [];
  const hasDetailPanel = /class\s*=\s*["'][^"']*detail-panel[^"']*["']/.test(html);
  if (!hasDetailPanel) {
    violations.push('HUD 使用了 topbar-hud--with-sidepanel（为右侧 detail-panel 让位），但页面未检测到 detail-panel 组件。若不需要侧面板，请使用纯 topbar-hud。');
  }
  return violations;
}

// ── CHECK 6.q: UE5 面板/标注层越位检查 ────────────────────────────────────
// alert-center / detail-panel / world-marker 等必须挂载在
// ue5-overlay-safe-area 内部，不能直接挂在 ue5-overlay-root 下。
function checkUe5PanelOutsideSafeArea(html, sceneId) {
  if (sceneId !== 'ue5_overlay') return [];
  const violations = [];
  const hasSafeArea = /class\s*=\s*["'][^"']*ue5-overlay-safe-area[^"']*["']/.test(html);
  if (hasSafeArea) return []; // safe-area 存在时不做此检测

  const hasAlertCenter = /class\s*=\s*["'][^"']*alert-center[^"']*["']/.test(html);
  const hasDetailPanel = /class\s*=\s*["'][^"']*detail-panel[^"']*["']/.test(html);
  const hasWorldMarker = /class\s*=\s*["'][^"']*world-marker[^"']*["']/.test(html);
  if (hasAlertCenter) violations.push('alert-center 检测到但 safe-area 缺失——面板必须挂载在 ue5-overlay-safe-area 容器内。');
  if (hasDetailPanel) violations.push('detail-panel 检测到但 safe-area 缺失——面板必须挂载在 ue5-overlay-safe-area 容器内。');
  if (hasWorldMarker) violations.push('world-marker 检测到但 safe-area 缺失——标注层必须挂载在 ue5-overlay-safe-area 容器内。');
  return violations;
}

// ── CHECK 6.r: UE5 根容器自造类名拦截 ─────────────────────────────────────
// 禁止用 overlay-main / custom-overlay 等非标准类名替代 ue5-overlay-root。
function checkUe5SelfMadeRootClass(html, sceneId) {
  if (sceneId !== 'ue5_overlay') return [];
  const hasRoot = /class\s*=\s*["'][^"']*ue5-overlay-root[^"']*["']/.test(html);
  if (hasRoot) return [];
  const selfMadePatterns = [
    { pattern: /class\s*=\s*["'][^"']*overlay-main[^"']*["']/, label: 'overlay-main' },
    { pattern: /class\s*=\s*["'][^"']*custom-overlay[^"']*["']/, label: 'custom-overlay' },
    { pattern: /class\s*=\s*["'][^"']*ue5-overlay-container[^"']*["']/, label: 'ue5-overlay-container' },
    { pattern: /class\s*=\s*["'][^"']*overlay-wrapper[^"']*["']/, label: 'overlay-wrapper' },
  ];
  const violations = [];
  for (const sp of selfMadePatterns) {
    if (sp.pattern.test(html)) {
      violations.push('检测到自造根容器类名 ' + sp.label + '。UE5 Overlay 的根容器必须使用 ue5-overlay-root。请改用标准类名。');
    }
  }
  return violations;
}

// ── CHECK 7: 资源引用文件可达性 ──────────────────────────────────────────
// echarts.min.js v5.6.0 已随技能包一同分发（scripts/echarts.min.js，~1MB）
const KNOWN_USER_PROVIDED = [];

function checkResourceRefs(refs, htmlFilePath) {
  const htmlDir = path.dirname(path.resolve(htmlFilePath));
  const broken = [];
  const ok = [];
  for (const ref of refs) {
    const refPath = ref.path;
    // Skip CDN and data URIs
    if (refPath.startsWith('http') || refPath.startsWith('//') || refPath.startsWith('data:')) {
      ok.push({ ...ref, status: 'cdn_or_external' });
      continue;
    }
    // Skip known user-provided files (documented as intentionally absent from package)
    if (KNOWN_USER_PROVIDED.some(re => re.test(refPath))) {
      ok.push({ ...ref, status: 'user_provided' });
      continue;
    }
    const absPath = path.resolve(htmlDir, refPath);
    if (fs.existsSync(absPath)) {
      ok.push({ ...ref, status: 'ok' });
    } else {
      broken.push({ ...ref, resolvedPath: absPath });
    }
  }
  return { ok, broken };
}

// ── CHECK 8: 裸 echarts.init() 检查 ─────────────────────────────────────
// 文件中使用了 echarts.init() 但未使用 LingJingChart.init()，视为 ERROR。
// 根据 SKILL.md §0.0.2、§1.2 与 §1.3：必须经由 LingJingChart.init() 初始化图表。
function checkBareEchartsInit(html) {
  const violations = [];
  const hasEchartsInit = /\becharts\s*\.\s*init\s*\(/.test(html);
  const hasLingJingInit = /\bLingJingChart\s*\.\s*init\s*\(/.test(html);
  if (hasEchartsInit && !hasLingJingInit) {
    // Extract the offending lines for context
    const lines = html.split('\n');
    lines.forEach(function(line, i) {
      if (/\becharts\s*\.\s*init\s*\(/.test(line)) {
        violations.push('Line ' + (i + 1) + ': ' + line.trim().substring(0, 80));
      }
    });
  }
  return violations;
}

// ── 运行所有检查 ──────────────────────────────────────────────────────────
const classes = extractClasses(htmlContent);
const refs = extractRefs(htmlContent);

const c1 = checkUnknownClasses(classes);
const c2 = checkStyleTagLeak(htmlContent);
const c3 = checkInlineStyles(htmlContent);
const c4 = checkDemoModifiers(classes);
const c5 = checkTableOverflow(htmlContent);
const c6 = checkFrameShell(htmlContent, scene);
const c6b = checkBSystemListGuard(htmlContent, scene, taskId);
const c6c = checkUe5Mode2Guard(htmlContent, scene, htmlPath);
const c6d = checkBSystemAdvancedListShell(htmlContent, scene, taskId);
const c6e = checkUe5Mode3Guard(htmlContent, scene, htmlPath);
const c6f = checkBSystemDetailGuard(htmlContent, scene, taskId);
const c6f2 = checkBSystemPlanningGuard(htmlContent, scene, taskId);
const c6f3 = checkBSystemOperationsWorkspaceGuard(htmlContent, scene, taskId);
const c6g = checkUe5SystemBarMissing(htmlContent, scene);
const c6h = checkFormalNavigationClosure(htmlContent, scene, htmlPath);
const c6i = checkBSystemSectionRhythm(htmlContent, scene);
const c6j = summarizeBSystemNavigation(htmlContent, scene);
const c6k = checkAiAssistantWorkspaceGuard(htmlContent, scene, taskId);
const c6l = checkBSystemNestedPrimaryCards(htmlContent, scene);
const c6m = checkUe5OverlayThemeContract(htmlContent, scene);
const c6n = checkUe5SafeAreaModeContract(htmlContent, scene);
const c6o = checkUe5TemplateGapContract(htmlContent, scene);
const c6p = checkUe5BannerWithoutShell(htmlContent, scene);
const c6q = checkUe5HudSafeAreaPairing(htmlContent, scene);
const c6r = checkUe5HudSidepanelWithoutPanel(htmlContent, scene);
const c6s = checkUe5PanelOutsideSafeArea(htmlContent, scene);
const c6t = checkUe5SelfMadeRootClass(htmlContent, scene);
const c7 = checkResourceRefs(refs, htmlPath);
const c7b = checkOfficialResourceSources(refs, htmlPath, scene, htmlContent);
const c8 = checkBareEchartsInit(htmlContent);

let templatePolicyResult = { policy: null, issues: [] };
let templateIndex = null;
if (skillVersion && skillVersion.examples) {
  templateIndex = buildTemplateIndexFromSkillVersion(skillVersion);
  templatePolicyResult = checkTemplatePolicy(htmlPath, scene, templateIndex, taskId);
}

// ── 构建报告 ──────────────────────────────────────────────────────────────
const failItems = [];

if (c1.unknown.length > 0)
  failItems.push({ check: 'unknown_classes', severity: 'ERROR', count: c1.unknown.length, detail: c1.unknown });
if (c1.demoOnly.length > 0)
  failItems.push({ check: 'demo_only_classes', severity: 'ERROR', count: c1.demoOnly.length, detail: c1.demoOnly });
if (c1.aliasUsed.length > 0)
  failItems.push({ check: 'alias_classes_not_normalized', severity: 'WARN', count: c1.aliasUsed.length, detail: c1.aliasUsed });
if (c1.candidateUsed.length > 0)
  failItems.push({ check: 'candidate_classes', severity: 'WARN', count: c1.candidateUsed.length,
    detail: c1.candidateUsed.map(c => c + ' (candidate 候选组件，业务已验证；设计未完善，禁止跨项目直接复制；晋升条件见 §2.7)') });
if (c1.projectScoped.length > 0)
  failItems.push({ check: 'project_scoped_classes', severity: 'WARN', count: c1.projectScoped.length,
    detail: c1.projectScoped.map(c => c + ' (pj-* 项目前缀类，§2.6 允许；确认已使用 CSS token，无硬编码值)') });
if (c2.length > 0)
  failItems.push({ check: 'style_tag_leak', severity: 'ERROR', count: c2.length, detail: c2.map(b => b.nonRootSelectors) });
if (c3.length > 0)
  failItems.push({ check: 'inline_style_leak', severity: 'WARN', count: c3.length, detail: c3.slice(0, 3) });
if (c4.length > 0)
  failItems.push({ check: 'demo_modifier_leak', severity: 'ERROR', count: c4.length, detail: c4 });
if (c5.length > 0)
  failItems.push({ check: 'table_overflow_missing_container', severity: 'ERROR', count: c5.length, detail: c5 });
if (c6.required && c6.missing && c6.missing.length > 0)
  failItems.push({ check: 'frame_shell_missing', severity: 'ERROR', count: c6.missing.length, detail: c6.missing });
if (Array.isArray(c6b) && c6b.length > 0)
  failItems.push({ check: 'b_system_list_left_filter_panel_forbidden', severity: 'ERROR', count: c6b.length, detail: c6b });
if (Array.isArray(c6c) && c6c.length > 0)
  failItems.push({ check: 'ue5_mode2_dock_or_double_panel_forbidden', severity: 'ERROR', count: c6c.length, detail: c6c });
if (Array.isArray(c6d) && c6d.length > 0)
  failItems.push({ check: 'b_system_advanced_list_shell_missing', severity: 'ERROR', count: c6d.length, detail: c6d });
if (Array.isArray(c6e) && c6e.length > 0)
  failItems.push({ check: 'ue5_mode3_shell_invalid', severity: 'ERROR', count: c6e.length, detail: c6e });
if (Array.isArray(c6f) && c6f.length > 0)
  failItems.push({ check: 'b_system_detail_dashboard_shell_forbidden', severity: 'ERROR', count: c6f.length, detail: c6f });
if (Array.isArray(c6f2) && c6f2.length > 0)
  failItems.push({ check: 'b_system_planning_shell_invalid', severity: 'ERROR', count: c6f2.length, detail: c6f2 });
if (Array.isArray(c6f3) && c6f3.length > 0)
  failItems.push({ check: 'b_system_operations_workspace_shell_invalid', severity: 'ERROR', count: c6f3.length, detail: c6f3 });
if (Array.isArray(c6g) && c6g.length > 0)
  failItems.push({ check: 'ue5_system_bar_missing', severity: 'ERROR', count: c6g.length, detail: c6g });
if (c6h.placeholder.length > 0)
  failItems.push({ check: 'fake_navigation_links', severity: 'ERROR', count: c6h.placeholder.length, detail: c6h.placeholder });
if (c6h.missingAnchors.length > 0)
  failItems.push({ check: 'navigation_anchor_target_missing', severity: 'ERROR', count: c6h.missingAnchors.length, detail: c6h.missingAnchors });
if (c6h.missingFiles.length > 0)
  failItems.push({ check: 'navigation_local_target_missing', severity: 'ERROR', count: c6h.missingFiles.length, detail: c6h.missingFiles });
if (Array.isArray(c6i) && c6i.length > 0)
  failItems.push({ check: 'b_system_section_rhythm_invalid', severity: 'ERROR', count: c6i.length, detail: c6i });
if (Array.isArray(c6l) && c6l.length > 0)
  failItems.push({ check: 'b_system_nested_primary_card_invalid', severity: 'ERROR', count: c6l.length, detail: c6l });
if (Array.isArray(c6m) && c6m.length > 0)
  failItems.push({ check: 'ue5_overlay_theme_contract_invalid', severity: 'ERROR', count: c6m.length, detail: c6m });
if (Array.isArray(c6n) && c6n.length > 0)
  failItems.push({ check: 'ue5_safe_area_mode_mismatch', severity: 'ERROR', count: c6n.length, detail: c6n });
if (Array.isArray(c6o) && c6o.length > 0)
  failItems.push({ check: 'ue5_template_gap_invalid', severity: 'ERROR', count: c6o.length, detail: c6o });
if (Array.isArray(c6p) && c6p.length > 0)
  failItems.push({ check: 'ue5_banner_without_shell', severity: 'ERROR', count: c6p.length, detail: c6p });
if (Array.isArray(c6q) && c6q.length > 0)
  failItems.push({ check: 'ue5_hud_safe_area_pairing', severity: 'ERROR', count: c6q.length, detail: c6q });
if (Array.isArray(c6r) && c6r.length > 0)
  failItems.push({ check: 'ue5_hud_sidepanel_without_panel', severity: 'WARN', count: c6r.length, detail: c6r });
if (Array.isArray(c6s) && c6s.length > 0)
  failItems.push({ check: 'ue5_panel_outside_safe_area', severity: 'ERROR', count: c6s.length, detail: c6s });
if (Array.isArray(c6t) && c6t.length > 0)
  failItems.push({ check: 'ue5_self_made_root_class', severity: 'ERROR', count: c6t.length, detail: c6t });
if (Array.isArray(c6k) && c6k.length > 0) {
  // 分拆 ERROR 与 WARN：母体错位标记为 ERROR，其余行为违规保持 ERROR
  const c6k_errors = c6k.filter(msg => msg.startsWith('[ERROR]') || !msg.startsWith('[WARN]'));
  const c6k_warns = c6k.filter(msg => msg.startsWith('[WARN]'));
  // 母体错位是独立的高优先级 check
  const c6k_origin_errors = c6k_errors.filter(msg => msg.includes('框架母体错位') || msg.includes('ai-workspace 被实现为 b-content'));
  const c6k_other_errors = c6k_errors.filter(msg => !c6k_origin_errors.includes(msg));
  if (c6k_origin_errors.length > 0)
    failItems.push({ check: 'ai_workspace_origin_mismatch', severity: 'ERROR', count: c6k_origin_errors.length, detail: c6k_origin_errors });
  if (c6k_other_errors.length > 0)
    failItems.push({ check: 'ai_assistant_workspace_guard_failed', severity: 'ERROR', count: c6k_other_errors.length, detail: c6k_other_errors });
  if (c6k_warns.length > 0)
    failItems.push({ check: 'ai_assistant_workspace_guard_warn', severity: 'WARN', count: c6k_warns.length, detail: c6k_warns });
}
if (c7.broken.length > 0)
  failItems.push({ check: 'broken_resource_refs', severity: 'ERROR', count: c7.broken.length, detail: c7.broken.map(r => r.path) });
if (c7b.collisions.length > 0)
  failItems.push({ check: 'official_resource_name_collision', severity: 'ERROR', count: c7b.collisions.length, detail: c7b.collisions });
if (c7b.missingRequired.length > 0)
  failItems.push({ check: 'official_resource_required_missing', severity: 'ERROR', count: c7b.missingRequired.length, detail: c7b.missingRequired });
if (c7b.unverified.length > 0)
  failItems.push({ check: 'official_resource_source_unverified', severity: 'WARN', count: c7b.unverified.length, detail: c7b.unverified });
if (c8.length > 0)
  failItems.push({ check: 'bare_echarts_init', severity: 'ERROR', count: c8.length, detail: c8 });

// 将模板分级策略检查结果纳入 failItems（如 blacklist / demo-only / limited 场景错用）
if (templatePolicyResult && Array.isArray(templatePolicyResult.issues) && templatePolicyResult.issues.length > 0) {
  templatePolicyResult.issues.forEach(issue => {
    const detail = issue.detail || [];
    const count = issue.count != null
      ? issue.count
      : (Array.isArray(detail) ? detail.length : 1);
    failItems.push({
      check: issue.check || 'template_policy_violation',
      severity: issue.severity || 'ERROR',
      count,
      detail,
    });
  });
}

const hasErrors = failItems.some(f => f.severity === 'ERROR');
const pass = !hasErrors;
const errorChecks = failItems.filter(f => f.severity === 'ERROR').map(f => f.check);
const warningChecks = failItems.filter(f => f.severity === 'WARN').map(f => f.check);
const errorCount = errorChecks.length;
const warnCount = warningChecks.length;
const exitCode = hasErrors ? 2 : (failItems.length > 0 ? 1 : 0);
const auditCommand = 'node scripts/skill-audit.js "' + htmlPath + '" --scene ' + scene + (taskId ? ' --task ' + taskId : '');

const frameShellValid = c6.required ? c6.missing.length === 0 : true;
const navigationClosureValid = scene === 'b_system'
  ? (c6h.placeholder.length === 0 && c6h.missingAnchors.length === 0 && c6h.missingFiles.length === 0)
  : true;
const deliveryBoundaryValid = scene === 'b_system'
  ? (c6h.placeholder.length === 0 && c6h.missingFiles.length === 0)
  : true;
const sectionRhythmValid = scene === 'b_system' ? c6i.length === 0 : 'N/A';
// ai_first_workspace_valid: 区分母体错位（origin_mismatch）与普通 guard 违规
const c6k_origin_errors = scene === 'ai_assistant' ? c6k.filter(msg => msg.includes('框架母体错位') || msg.includes('ai-workspace 被实现为 b-content')) : [];
const c6k_guard_errors = scene === 'ai_assistant' ? c6k.filter(msg => !msg.startsWith('[WARN]') && !c6k_origin_errors.includes(msg)) : [];
const aiWorkspaceOriginValid = scene === 'ai_assistant' ? c6k_origin_errors.length === 0 : 'N/A';
const aiFirstWorkspaceValid = scene === 'ai_assistant' ? c6k.length === 0 : 'N/A';
const resourceClosureOk = c7.broken.length === 0;
const officialResourceSourceValid = c7b.valid;
const hardDeliveryGatePass = !hasErrors
  && frameShellValid
  && navigationClosureValid
  && deliveryBoundaryValid
  && resourceClosureOk
  && officialResourceSourceValid;
const deliveryScope = hardDeliveryGatePass ? 'partial' : 'prototype';

const report = {
  _meta: { auditor: 'skill-audit.js v1.3.0', skill_version: '3.1.0' },
  file: htmlPath,
  page_path: path.resolve(htmlPath),
  scene,
  task_id: taskId,
  audit_command: auditCommand,
  timestamp: new Date().toISOString(),
  pass,
  summary: {
    total_classes: classes.length,
    unknown_classes: c1.unknown.length,
    demo_only_classes: c1.demoOnly.length,
    alias_not_normalized: c1.aliasUsed.length,
    candidate_classes: c1.candidateUsed.length,
    project_scoped_classes: c1.projectScoped.length,
    style_tag_violations: c2.length,
    inline_style_violations: c3.length,
    demo_modifier_leaks: c4.length,
    table_overflow_issues: c5.length,
    frame_shell_missing: c6.required ? c6.missing.length : 'N/A',
    frame_shell_valid: c6.required ? frameShellValid : 'N/A',
    navigation_closure_valid: scene === 'b_system' ? navigationClosureValid : 'N/A',
    delivery_boundary_valid: scene === 'b_system' ? deliveryBoundaryValid : 'N/A',
    section_rhythm_valid: sectionRhythmValid,
    ai_first_workspace_valid: aiFirstWorkspaceValid,
    ai_workspace_origin_valid: aiWorkspaceOriginValid,
    ai_first_workspace_violations: scene === 'ai_assistant' ? c6k.length : 'N/A',
    ai_workspace_origin_errors: scene === 'ai_assistant' ? c6k_origin_errors.length : 'N/A',
    implemented_page_count: c6j.implementedPageCount,
    future_page_count: c6j.futurePageCount,
    planned_page_count: 'MANUAL_REQUIRED',
    delivered_page_count: 'MANUAL_REQUIRED',
    core_page_count: 'MANUAL_REQUIRED',
    delivery_scope: deliveryScope,
    delivery_scope_basis: 'machine_lower_bound_only',
    style_integrity_valid: c2.length === 0 && c3.length === 0,
    broken_resource_refs: c7.broken.length,
    resource_closure_ok: resourceClosureOk,
    official_resource_source_valid: officialResourceSourceValid,
    official_resource_required: c7b.required,
    official_resource_verified: c7b.verified,
    official_resource_missing: c7b.missingRequired,
    official_resource_unverified: c7b.unverified,
    bare_echarts_init: c8.length,
    audit_exit_code: exitCode,
    blocking_error_checks: errorChecks,
    warning_checks: warningChecks,
    template_grade: templatePolicyResult && templatePolicyResult.policy ? templatePolicyResult.policy.grade : 'unknown',
    template_categories: templatePolicyResult && templatePolicyResult.policy ? templatePolicyResult.policy.categories : [],
    template_scene_from_registry: templatePolicyResult && templatePolicyResult.policy ? templatePolicyResult.policy.scene : null,
    template_allowed_tasks: templatePolicyResult && templatePolicyResult.policy ? templatePolicyResult.policy.allowed_tasks : [],
  },
  fail_items: failItems,
  delivery_gate: pass
    ? 'PASS — 可继续交付'
    : 'FAIL — 禁止声称已完成交付，必须修复 ERROR 项后重新运行审计',
};

// ── 写 JSON 报告 ──────────────────────────────────────────────────────────
const reportPath = path.join(path.dirname(path.resolve(htmlPath)), 'audit-report.json');
fs.writeFileSync(reportPath, JSON.stringify(report, null, 2));

// ── 控制台输出 ────────────────────────────────────────────────────────────
const RED   = '\x1b[31m';
const GREEN = '\x1b[32m';
const YELLOW= '\x1b[33m';
const CYAN  = '\x1b[36m';
const BOLD  = '\x1b[1m';
const RESET = '\x1b[0m';

console.log('\n' + BOLD + '── skill-audit.js v1.3.0 ──' + RESET);
console.log(CYAN + 'File:  ' + RESET + htmlPath);
console.log(CYAN + 'Scene: ' + RESET + scene);
console.log(CYAN + 'Classes found: ' + RESET + classes.length);
console.log('');

if (failItems.length === 0) {
  console.log(GREEN + BOLD + '✓ PASS — 全部检查通过' + RESET);
} else {
  failItems.forEach(item => {
    const color = item.severity === 'ERROR' ? RED : YELLOW;
    console.log(color + BOLD + '[' + item.severity + '] ' + item.check + RESET + ' (' + item.count + ')');
    if (Array.isArray(item.detail)) {
      item.detail.slice(0, 5).forEach(d => {
        const line = typeof d === 'object' ? JSON.stringify(d) : String(d);
        console.log('  ' + line.substring(0, 100));
        if (item.check === 'unknown_classes' && FIX_HINTS[d]) {
          console.log('  ' + YELLOW + FIX_HINTS[d] + RESET);
        }
      });
      if (item.detail.length > 5) console.log('  ... (' + (item.detail.length - 5) + ' more)');
    }
  });
  console.log('');
  if (hasErrors) {
    console.log(RED + BOLD + '✗ FAIL — 存在 ERROR 项，禁止声称已完成规范交付' + RESET);
  } else {
    console.log(YELLOW + BOLD + '⚠ WARN — 无 ERROR，但有警告项需处理' + RESET);
  }
}

console.log('');
const summaryColor = exitCode === 2 ? RED : exitCode === 1 ? YELLOW : GREEN;
console.log(summaryColor + BOLD +
  'SUMMARY  ERROR: ' + errorCount +
  '  WARN: ' + warnCount +
  '  exit=' + exitCode +
  RESET);
console.log('Report: ' + reportPath);
console.log('resource_closure_ok: ' + (report.summary.resource_closure_ok ? GREEN + 'true' : RED + 'false') + RESET);
console.log('official_resource_source_valid: ' + (report.summary.official_resource_source_valid ? GREEN + 'true' : YELLOW + 'false') + RESET);
console.log('delivery_scope(lower-bound): ' + CYAN + report.summary.delivery_scope + RESET);
console.log('');

// 退出码：0 = 全部通过，1 = 仅 WARN（可接受），2 = 有 ERROR（阻断）
process.exit(exitCode);
