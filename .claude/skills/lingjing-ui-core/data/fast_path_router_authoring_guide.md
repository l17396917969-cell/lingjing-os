# fast_path_router.json — Authoring Guide

> 适用版本：v0.4.0+  
> 本文件是 `fast_path_router.json` 的编写规范，新增或修改 route 时必须对照此文档。

---

## 1. 文件结构

```json
{
  "version": "0.4.0",
  "routes": [ ...route对象数组... ]
}
```

`version` 遵循语义化版本：新增 route → patch+1；字段结构变更 → minor+1；破坏性重命名 → major+1。

---

## 2. Route 对象字段说明

### 2.1 必填字段（所有 route）

| 字段 | 类型 | 说明 |
|------|------|------|
| `task_id` | string | 唯一标识，snake_case，格式：`{scene}_{page_type}[_{variant}]` |
| `scene` | string | 场景域：`b_system` / `ue5_overlay` / `ai_workspace` / `presentation` |
| `status` | string | `active` / `deprecated` / `experimental` |
| `frame_shell` | string | 完整 DOM 层级路径，不得缩写 |
| `style_entry` | string | CSS 入口路径，相对于 lingjing-ui-core 根目录 |
| `page_type_def` | string | 一句话定义本页型的边界：是什么、不是什么 |
| `stop_condition_zh` | object | 见 §2.4 |
| `deep_path_triggers` | array\<string\> | 触发深路径的条件列表，至少 1 条 |

### 2.2 新式 route 必填字段（b_system / ue5_overlay）

| 字段 | 类型 | 说明 |
|------|------|------|
| `page_type` | string | 页型短名：`list` / `dashboard` / `detail` / `advanced_list` / `overlay` 等 |
| `match_signals` | array\<string\> | 触发本 route 的关键词，中英文均可，≥5 条 |
| `layout_rule` | array\<string\> | DOM 结构约束，每条一个规则，顺序即优先级 |
| `required_modules` | array\<string\> | 必须出现的模块，缺一不可 |
| `forbidden` | array\<string\> | 明确禁止的写法，每条描述一个反模式 |
| `template_ref` | string | 参照模板路径，格式：`路径（grade，说明）` |
| `template_grade` | string | `canonical` / `candidate` / `reference` |

### 2.3 可选字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `modules_one_of` | array\<string\> | 二选一模块组，配合 `module_choice_rule` 使用 |
| `module_choice_rule` | string | 解释 `modules_one_of` 的选择逻辑 |
| `optional_modules` | array\<string\> | 按需使用的模块 |
| `required_modules_min_one_of` | array\<string\> | 至少选一的模块组（与 `modules_one_of` 区别：后者恰好选一） |
| `reclassify_to` | string | 升级/降级路由目标，格式：`task_id（触发条件说明）` |
| `description_zh` | string | 补充说明，不替代 `page_type_def` |
| `_comment` | string | 内部注释，不对外暴露 |

### 2.4 stop_condition_zh 结构

```json
{
  "conditions": [
    "scene = {scene} 命中",
    "task_id = {task_id} 命中",
    "frame_shell = {完整frame_shell值} 已明确",
    "style_entry = {css文件名} 已明确",
    "调用方项目落点已确认",
    "未触发任何 deep_path_triggers"
  ],
  "next_action": "直接输出 PRE-GEN，跳过 scene_coverage_matrix.yml / class_registry.json / playbook 首轮读取；class_registry 类名校验后置到 skill-audit.js 阶段"
}
```

**规则：**
- `conditions` 中 `frame_shell =` 那条必须包含 `frame_shell` 字段的**完整值**，不得缩写
- `next_action` 对于标准 b_system route 统一使用上方模板文本，不要自由发挥
- 条件顺序：scene → task_id → page_type（如有）→ frame_shell → style_entry → 项目落点 → deep_path_triggers

---

## 3. 废弃字段对照表

以下字段已废弃，**禁止在新 route 中使用**，存量 route 中如发现需立即改名：

| 废弃字段 | 替换字段 | 说明 |
|----------|----------|------|
| `deep_path_triggers_zh` | `deep_path_triggers` | 去掉 `_zh` 后缀 |
| `shared_frame_shell` | `frame_shell` | 去掉 `shared_` 前缀 |
| `required_modules_any_of` | `modules_one_of` | 语义更精确（恰好选一） |
| `escalate_to` | `reclassify_to` | 统一升降级方向为 reclassify |
| `downgrade_to` | `reclassify_to` | 同上 |
| `fallback_to` | `reclassify_to` | 同上 |

---

## 4. 新增 Route 流程

1. **确认 task_id 不重复**：在现有 routes 中 grep `task_id`
2. **填写必填字段**：按 §2.1 + §2.2 逐项填写
3. **frame_shell 完整性**：`stop_condition_zh.conditions` 中的 `frame_shell =` 条目必须与 `frame_shell` 字段值**字符串完全一致**
4. **deep_path_triggers 至少 1 条**：包含"需要验证/回归/对标/审计取证"和"框架层出现争议"两条兜底项
5. **page_type_def 边界清晰**：格式为"是什么；不是什么"，一句话内说清
6. **运行 audit 脚本验证**：

```bash
cd lingjing-ui-core/data
python -c "
import json
d = json.load(open('fast_path_router.json', encoding='utf-8'))
dep = ['deep_path_triggers_zh','shared_frame_shell','required_modules_any_of','escalate_to','downgrade_to','fallback_to']
dep_fail = [(r['task_id'], [k for k in dep if k in r]) for r in d['routes'] if any(k in r for k in dep)]
fs_fail = [r['task_id'] for r in d['routes'] if r.get('frame_shell') and not any(r['frame_shell'] in c for c in r.get('stop_condition_zh',{}).get('conditions',[]))]
ptd_fail = [r['task_id'] for r in d['routes'] if 'page_type_def' not in r]
print('deprecated:', dep_fail or 'PASS')
print('frame_shell in stop_condition:', fs_fail or 'PASS')
print('page_type_def:', ptd_fail or 'PASS')
"
```

---

## 5. template_grade 说明

| grade | 含义 | 使用方式 |
|-------|------|----------|
| `canonical` | 权威模板，结构已冻结 | 可直接作为骨架基础 |
| `candidate` | 候选模板，结构稳定但未冻结 | 参照物，不得机械复刻 |
| `reference` | 参考样例，仅供理解意图 | 不得直接使用结构 |

---

## 6. 新式 vs 旧式 Route 差异

当前文件中存在两代 route 格式：

**新式（b_system / ue5_overlay）**：包含 `match_signals`、`layout_rule`、`required_modules`、`forbidden`、`page_type`，结构完整，支持 fast-path 直出。

**旧式（ai_workspace / presentation）**：缺少 `match_signals`、`layout_rule`、`required_modules`、`forbidden`，依赖 `primary_templates`、`pilot_role`、`authority_refs` 等老字段。旧式 route 不参与 fast-path 直出，仍走 deep-path 流程。

升级旧式 route 到新式时，需补全 §2.2 所有必填字段，并移除旧式专有字段（`primary_templates`、`pilot_role`、`authority_refs`、`minimal_execution_pack_zh`、`minimum_redlines_zh`、`required_companion_resources`、`page_types`）。

---

## 7. 版本变更记录

| 版本 | 变更 |
|------|------|
| 0.4.0 | 废弃字段全部改名；补全 8 条 route 的 `page_type_def`；修正 `stop_condition_zh` frame_shell 完整值 |
| 0.3.x | 新增 b_system 四条 route + ue5_overlay_shared_skeleton |
| 0.2.x | 初始 ai_workspace / presentation 两条 route |
