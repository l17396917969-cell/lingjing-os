import { test, expect, type Page } from '@playwright/test';

/**
 * 角色截图回归 Harness（零侵入：不碰业务代码，只截图 + 像素 diff）。
 *
 * 设计：每个角色设 localStorage 的 lyz_user_role 后进首页，截决策区。
 * playwright 的 toHaveScreenshot 自带基线管理 —— 首次跑生成基线（-u），
 * 之后每跑对比基线、变化即报 diff 图（report 变化，不判断对错，人来看 diff）。
 *
 * 跑法：
 *   首次/有意更新基线: npx playwright test role-screenshots --update-snapshots
 *   日常回归:          npx playwright test role-screenshots
 *
 * 角色取自 RoleContext.VALID_ROLES：admin / procurement / engineer / workshop_supervisor。
 */

const ROLES = ['procurement', 'engineer', 'workshop_supervisor', 'admin'] as const;

async function gotoHomeAsRole(page: Page, role: string) {
  // 关键：用 addInitScript 在页面任何脚本（含 React/RoleContext.loadRole）执行前
  // 就把 role 写进 localStorage。SPA 同源二次 goto 不重载 React，先 goto 再 setItem
  // 那一套 loadRole 已经读过旧值了，role 切不过去（06-23 踩的坑）。
  await page.addInitScript((r) => {
    localStorage.setItem('lyz_user_role', r as string);
  }, role);
  // 注意：决策卡 8s 轮询，网络永不 idle —— 不能用 networkidle，会必然超时
  await page.goto('http://localhost:5173/', { waitUntil: 'domcontentloaded' });
  // 等决策区轮询拿到数据（决策卡 8s 轮询，首屏 fetch 完成后渲染）
  await page.waitForTimeout(5000);
}

test.describe('角色首页决策区截图回归', () => {
  for (const role of ROLES) {
    test(`role=${role} 首页全貌`, async ({ page }) => {
      await gotoHomeAsRole(page, role);
      // 全页截图：捕获决策区 + 时间轴 + 意图区的整体布局
      await expect(page).toHaveScreenshot(`home-${role}.png`, {
        fullPage: true,
        // 屏蔽动态时间戳类文本带来的噪声 diff（流动背景动画、相对时间）
        animations: 'disabled',
        maxDiffPixelRatio: 0.02,
      });
    });
  }
});
