import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { AppProvider } from '@/context/AppContext';
import AiDiscoveryLogPage from '@/pages/AiDiscoveryLogPage';

const sampleDiscoveries = [
  {
    id: 'disc-aaaa',
    name: '湿度异常预警',
    ontology_nodes: ['obj:AirSensor', 'obj:QualityIssue'],
    logic: '湿度异常预警\nMATCH (s:AirSensor)-[:relatesTo]->(q:QualityIssue) WHERE s.humidity > 75 RETURN q\n潜在关联：高湿度环境下质量问题频发。',
    source: 'auto',
    discovered_at: '2026-04-08T01:00:00+00:00',
    queries: [
      {
        node: 'obj:AirSensor',
        object_type: { display_name: '空气传感器', source_system: 'IoT', mcp_tool: 'list_air_sensors' },
        instances: [
          { id: 1, name: 'Sensor-A', humidity: 78 },
          { id: 2, name: 'Sensor-B', humidity: 82 },
        ],
      },
    ],
  },
  {
    id: 'disc-bbbb',
    name: '人工触发示例',
    ontology_nodes: ['obj:WorkOrder', 'obj:PartDefinition'],
    logic: '人工触发示例\n手动触发的发现描述',
    source: 'manual',
    discovered_at: '2026-04-08T02:30:00+00:00',
  },
];

function setupFetch(initial = sampleDiscoveries) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    if (url === '/discoveries' && (!init || init.method === undefined || init.method === 'GET')) {
      return new Response(JSON.stringify({ discoveries: initial }), { status: 200 });
    }
    if (url === '/discoveries/run' && init?.method === 'POST') {
      return new Response(JSON.stringify({ id: 'disc-new', name: '新发现', ontology_nodes: [], logic: '', source: 'manual-trigger', discovered_at: '2026-04-08T03:00:00+00:00' }), { status: 200 });
    }
    if (url.endsWith('/ontology/graph')) {
      return new Response(JSON.stringify({ nodes: [], edges: [] }), { status: 200 });
    }
    return new Response('not found', { status: 404 });
  });
  vi.stubGlobal('fetch', fetchMock);
  return { fetchMock, calls };
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/define/discoveries']}>
      <AppProvider>
        <AiDiscoveryLogPage />
      </AppProvider>
    </MemoryRouter>,
  );
}

describe('AiDiscoveryLogPage', () => {
  beforeEach(() => {
    setupFetch();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('renders the header and discovery count', async () => {
    renderPage();
    expect(screen.getByText('AI 发现日志')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('2 条发现')).toBeInTheDocument();
    });
  });

  it('lists discoveries from the backend', async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('湿度异常预警')).toBeInTheDocument();
      expect(screen.getByText('人工触发示例')).toBeInTheDocument();
    });
  });

  it('shows source badge (auto vs manual)', async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('自动')).toBeInTheDocument();
      expect(screen.getByText('手动')).toBeInTheDocument();
    });
  });

  it('expands a discovery to show its full logic when clicked', async () => {
    const user = userEvent.setup();
    renderPage();
    const item = await screen.findByText('湿度异常预警');
    await user.click(item);
    await waitFor(() => {
      expect(
        screen.getByText(/MATCH \(s:AirSensor\)/),
      ).toBeInTheDocument();
    });
  });

  it('renders the instance data table when expanded', async () => {
    const user = userEvent.setup();
    renderPage();
    const item = await screen.findByText('湿度异常预警');
    await user.click(item);
    await waitFor(() => {
      expect(screen.getByText('实例数据')).toBeInTheDocument();
      expect(screen.getByText('空气传感器')).toBeInTheDocument();
      expect(screen.getByText('Sensor-A')).toBeInTheDocument();
      expect(screen.getByText('Sensor-B')).toBeInTheDocument();
      // Header column rendered
      expect(screen.getByText('humidity')).toBeInTheDocument();
    });
  });

  it('triggers a discovery run when "立即运行" is clicked', async () => {
    const user = userEvent.setup();
    const { calls } = setupFetch();
    renderPage();
    await screen.findByText('湿度异常预警');
    const runBtn = screen.getByRole('button', { name: /立即运行/ });
    await user.click(runBtn);
    await waitFor(() => {
      expect(calls.some((c) => c.url === '/discoveries/run' && c.init?.method === 'POST')).toBe(true);
    });
  });

  it('shows empty state when no discoveries', async () => {
    setupFetch([]);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/暂无 AI 发现记录/)).toBeInTheDocument();
    });
  });
});
