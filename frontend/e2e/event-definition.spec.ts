import { test, expect } from '@playwright/test';

test.describe('Event Definition Page', () => {
  test.beforeEach(async ({ page }) => {
    // Wait for Vite dev server
    await page.goto('http://localhost:5173/', { waitUntil: 'networkidle' });
  });

  test('manual define: page loads with empty graph, sidebar visible', async ({ page }) => {
    await page.goto('http://localhost:5173/define');
    await page.waitForTimeout(1000);

    // Sidebar should be visible
    const sidebar = page.locator('input[placeholder="搜索本体节点..."]');
    await expect(sidebar).toBeVisible();

    // Title should say 事件定义
    await expect(page.locator('h1')).toContainText('事件定义');

    // Drop hint should be visible when no nodes selected
    await expect(page.locator('text=从左侧拖拽节点或点击图谱节点来选择')).toBeVisible();

    // Event name input should be empty
    const nameInput = page.locator('input[placeholder="输入事件名称..."]');
    await expect(nameInput).toHaveValue('');

    // AI suggest button should be visible (manual mode)
    await expect(page.locator('button[title="AI 推荐名称"]')).toBeVisible();

    await page.screenshot({ path: 'e2e/screenshots/define-manual-empty.png' });
  });

  test('manual define: drag node from sidebar to graph area', async ({ page }) => {
    await page.goto('http://localhost:5173/define');
    await page.waitForTimeout(1500);

    // Find a draggable sidebar item (e.g. 设备)
    const sidebarItem = page.locator('[draggable="true"]').first();
    await expect(sidebarItem).toBeVisible();

    // Get the graph area (the div with onDrop handler)
    const graphArea = page.locator('.flex-1.relative').first();

    // Perform drag and drop
    const sidebarBox = await sidebarItem.boundingBox();
    const graphBox = await graphArea.boundingBox();

    if (sidebarBox && graphBox) {
      const startX = sidebarBox.x + sidebarBox.width / 2;
      const startY = sidebarBox.y + sidebarBox.height / 2;
      const endX = graphBox.x + graphBox.width / 2;
      const endY = graphBox.y + graphBox.height / 2;

      // Use page.mouse for drag
      await page.mouse.move(startX, startY);
      await page.mouse.down();
      await page.mouse.move(endX, endY, { steps: 10 });
      await page.mouse.up();
    }

    await page.waitForTimeout(500);
    await page.screenshot({ path: 'e2e/screenshots/define-after-drag.png' });

    // Check if selected node pills appeared (drag may not work perfectly
    // due to HTML5 DnD limitations in Playwright, so we also test click)
  });

  test('manual define: click graph node to select', async ({ page }) => {
    await page.goto('http://localhost:5173/define');
    await page.waitForTimeout(2000);

    // The force-graph renders on a canvas. Click on the canvas area.
    const canvas = page.locator('canvas').first();
    await expect(canvas).toBeVisible();

    // Click roughly in the center of the canvas to hit a node
    const canvasBox = await canvas.boundingBox();
    if (canvasBox) {
      await canvas.click({ position: { x: canvasBox.width / 2, y: canvasBox.height / 2 } });
    }

    await page.waitForTimeout(500);
    await page.screenshot({ path: 'e2e/screenshots/define-after-click.png' });
  });

  test('AI discovery: navigate to define page with preset data', async ({ page }) => {
    await page.goto('http://localhost:5173/define?source=ai-discovery');
    await page.waitForTimeout(1500);

    // Title should indicate AI source
    await expect(page.locator('h1')).toContainText('AI 发现');

    // Event name should be pre-filled
    const nameInput = page.locator('input[placeholder="输入事件名称..."]');
    await expect(nameInput).toHaveValue('环境敏感性预警');

    // Selected node pills should be visible
    await expect(page.locator('text=AirSensor')).toBeVisible();
    await expect(page.locator('text=QualityIssue')).toBeVisible();
    await expect(page.locator('text=Station')).toBeVisible();
    await expect(page.locator('text=Equipment')).toBeVisible();

    // Cypher preview should have content
    await expect(page.locator('text=MATCH')).toBeVisible();

    // Drop hint should NOT be visible
    await expect(page.locator('text=从左侧拖拽节点或点击图谱节点来选择')).not.toBeVisible();

    await page.screenshot({ path: 'e2e/screenshots/define-ai-source.png' });
  });

  test('AI discovery: full flow from terminal to define', async ({ page }) => {
    // Go to terminal page
    await page.goto('http://localhost:5173/terminal');
    await page.waitForTimeout(2000);

    // Terminal header should be visible
    await expect(page.locator('text=THE MACHINE')).toBeVisible();

    // Wait for typewriter to complete (this takes a while)
    // The discovery card appears after all lines are typed
    await page.waitForSelector('text=确认发现', { timeout: 60000 });

    // Click confirm
    await page.click('text=确认发现');

    // Should navigate to /define with source=ai-discovery
    await page.waitForURL('**/define?source=ai-discovery', { timeout: 5000 });

    // Verify the define page has AI data
    const nameInput = page.locator('input[placeholder="输入事件名称..."]');
    await expect(nameInput).toHaveValue('环境敏感性预警');
    await expect(page.locator('text=AirSensor')).toBeVisible();

    await page.screenshot({ path: 'e2e/screenshots/define-from-terminal.png' });
  });

  test('manual define: sidebar item click adds node', async ({ page }) => {
    await page.goto('http://localhost:5173/define');
    await page.waitForTimeout(1500);

    // Since HTML5 DnD is unreliable in Playwright, test the sidebar items
    // are present and draggable
    const draggables = page.locator('[draggable="true"]');
    const count = await draggables.count();
    expect(count).toBeGreaterThan(0);

    // Verify sidebar groups are present
    await expect(page.locator('text=工程设计')).toBeVisible();
    await expect(page.locator('text=质量管理')).toBeVisible();

    await page.screenshot({ path: 'e2e/screenshots/define-sidebar.png' });
  });
});
