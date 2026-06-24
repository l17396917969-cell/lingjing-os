# 角色回归 Harness

零侵入的角色截图回归工具。不碰业务代码,只跑类型检查 + 单测 + 角色首页截图比对。

## 这是什么

每次改了角色系统、决策卡布局、首页结构,跑一次 `verify.cmd` 就能知道:

- 类型有没有破 (tsc)
- 单测有没有挂 (vitest)
- 四个角色的首页和上次比有没有视觉变化 (playwright 截图 diff)

截图门**只报不判**:它生成 diff 图,对错由人看。这样既挡住了"无意中改坏别的角色"的回归,又不会因为一次有意改版就一直误报。

## 跑法

前提:**后端 8082 / 8083 必须已经起好**(Harness 只探针,不替你起)。

```
backend\start-backend.cmd        # 先起后端(如果没起)
harness\verify.cmd               # 日常回归:比对已有基线
harness\verify.cmd --update      # 有意改了 UI 后:更新基线
```

四道闸顺序执行,任一失败即停:

| 闸 | 内容 | 失败处理 |
|----|------|----------|
| 1 | `tsc --noEmit` | 修类型 |
| 2 | `vitest run` | 修单测 |
| 3 | netstat 探 8082/8083 LISTENING | 先起后端 |
| 4 | `playwright test role-screenshots` | 看 diff 报告,人判断 |

第 4 闸出 diff 时:

```
cd frontend && npx playwright show-report     # 看 diff 图
harness\verify.cmd --update                    # 确认是有意改动后,更新基线
```

## 数据契约(重要)

**verify.cmd 故意不碰任何数据文件。** 后端是常驻进程,`_proposal_store` 在内存里,
任何处置动作都会触发 `_save_proposals()` 回写 `backend/proposals.json`。如果 Harness
在跑的时候去改这个文件,会和后端抢写 —— 这正是零侵入原则要避开的。

所以**截图的数据干净度由你负责**,规则很简单:

> 更新基线(`--update`)前,从干净 seed 重启后端。

干净重启 = 让 `backend/proposals.json` 回到 seed 状态再起后端:

```
backend\stop-backend.cmd
copy backend\seed\proposals.json backend\proposals.json        # 回到出厂 30 条
echo {} > backend\data\overlay\object_state.json               # 清掉处置 overlay
backend\start-backend.cmd                                      # 起后端,扫描重新生成
```

后端启动时会从 mock_data 重新跑巡检扫描,把 901 权限卡、PO 逾期/预警卡等
确定性地再生成出来(基于 mock 里的固定 `end_date` / `remaining_days`,不带随机)。
重启后 `proposals.json` 应该是 36 条(seed 30 + 扫描 6)。

**日常回归(不带 --update)对数据干净度不敏感** —— 它只是和基线比,数据漂了顶多
让你多看一眼 diff,不会污染基线。只有 `--update` 那一下才需要保证数据是干净 seed 态。

## 角色

截图覆盖 `RoleContext.VALID_ROLES` 四个角色:

- `procurement` 采购员
- `engineer` 工艺员
- `workshop_supervisor` 车间主任(901 权限卡归这个角色)
- `admin` 管理员(看全部卡)

角色通过 `localStorage.lyz_user_role` 注入,playwright 在进首页前设好。

## 文件

```
harness/
  verify.cmd          # 编排入口(CRLF)
  README.md           # 本文件
frontend/
  e2e/
    role-screenshots.spec.ts          # 截图用例
    role-screenshots.spec.ts-snapshots/   # playwright 基线(首次 --update 生成)
```
