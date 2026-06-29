# 📚 LingJing Core 文档导航与版本状态一览

> 目的：帮助 AI 工具和开发者快速区分「当前活入口 / 运行期文档 / 参考材料」，避免默认搜索直接落到旧稿或低频材料。
> 当前主版本：v3.2.0
> 注：历史回归报告、迭代规划、阶段验证、archive 归档已外移至仓库父级目录的 `04-分析与复盘/` 与 `00-总览与规划/`，本包内 `docs/` 只保留运行期文档与参考材料。

---

## 1. 首读入口

优先按下面顺序读取：

1. `../SKILL.md` — 主执行协议
2. `../TRUTH_SOURCES.md` — 真值源与优先级总览
3. `../scene_coverage_matrix.yml` — 场景 / Level 机器真值源
4. `operations/QUICKSTART_FOR_AGENT.md` — AI 快速起步卡
5. `operations/CLAUDE_CODE_START_HERE.md` — 仓库内执行入口
6. `REPO_STRUCTURE_GUIDE.md` — 仓库结构与资产归属说明

> 若只是想知道“文档现在怎么分层”，先看 `REPO_STRUCTURE_GUIDE.md`；若想直接进入运行主线，先看 `operations/`。

---

## 2. `docs/` 分层说明

### 2.1 `operations/` — 当前活文档 / 运行期主链

这里放仍会直接影响执行路径的文档：

- `operations/QUICKSTART_FOR_AGENT.md`
- `operations/CLAUDE_CODE_START_HERE.md`
- `operations/ROUTING_DECISION_PROTOCOL.md`
- `operations/EXTENSION_GUARD.md`
- `operations/b-system-layout-playbook.md`
- `operations/ue5-overlay-layout-playbook.md`
- `operations/dual_pack_fast_path.md`

### 2.2 `reference/` — 地图 / 索引 / 查表 / 实践参考

这里放需要按需查阅、但不是默认首读的说明层：

- `reference/system-template-map.md`
- `reference/ue5-template-map.md`
- `reference/CLASS_NAME_REFERENCE.md`
- `reference/b-system-composition-recipes.md`
- `reference/TEMPLATE_ASSET_REFERENCE_MAP.md`
- `reference/CODE_SNIPPETS.md`
- `reference/css-token-reference.md`
- `reference/BEST_PRACTICES.md`
- `reference/玻璃效果组件使用指南.md`

---

## 3. 当前主线阅读建议

### 3.1 做规则判断 / 模板决策
`../SKILL.md` → `../TRUTH_SOURCES.md` → `../scene_coverage_matrix.yml` → `operations/ROUTING_DECISION_PROTOCOL.md` → 对应 playbook / template map

### 3.2 查类名 / 模板 / 资产归属
`reference/CLASS_NAME_REFERENCE.md` → `reference/system-template-map.md` / `reference/ue5-template-map.md` → `../examples/README.md`

### 3.3 做 UX/UI handoff 对齐
`lingjing-ux-core/README.md` → `lingjing-ux-core/docs/UX_UI_ALIGNMENT_PLAN.md` → `lingjing-ux-core/docs/UX_UI_CROSSWALK.md` → `lingjing-ux-core/docs/UX_UI_HANDOFF_REGRESSION.md`


---

## 4. 使用提醒

- 若文档口径冲突，仍以 `../SKILL.md` + `../scene_coverage_matrix.yml` 为准。
- 如果你需要仓库目录级导航，而不是文档级导航，请转到 `REPO_STRUCTURE_GUIDE.md`。
- 历史回归 / 阶段验证 / 迭代规划等过程文档已外移到仓库父级 `04-分析与复盘/`、`00-总览与规划/`，本包内不再保留。
