import { useState, useEffect } from 'react';
import {
  Box, ChevronDown, ChevronRight, CheckCircle2,
  AlertCircle, RefreshCw,
} from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

const MCP_TOOLS: Record<string, {
  label: string;
  system: string;
  sourceClass: string;
  tools: { tool: string; label: string }[];
}> = {
  WMS: {
    label: 'WMS 仓储管理系统',
    system: 'WMS',
    sourceClass: 'pj-schema-source--wms',
    tools: [
      { tool: 'wms_list_parts',            label: '零件列表' },
      { tool: 'wms_get_stock_level',        label: '库存查询' },
      { tool: 'wms_list_low_stock',         label: '缺料清单' },
      { tool: 'wms_list_suppliers',         label: '供应商列表' },
      { tool: 'wms_create_purchase_order',  label: '创建采购单' },
      { tool: 'wms_add_stock_note',         label: '库存备注' },
      { tool: 'wms_list_tools',             label: '刀具库存' },
      { tool: 'wms_match_tools_for_mo',     label: '刀具匹配工单' },
      { tool: 'wms_list_purchase_orders',   label: '采购单列表' },
      { tool: 'wms_list_parts_category',    label: '零件分类' },
      { tool: 'wms_get_part_detail',        label: '零件详情' },
      { tool: 'wms_create_supplier',        label: '创建供应商' },
    ],
  },
  MES: {
    label: 'MES 制造执行系统',
    system: 'MES',
    sourceClass: 'pj-schema-source--mes',
    tools: [
      { tool: 'mes_list_work_orders',   label: '生产工单' },
      { tool: 'mes_get_work_order_bom', label: '工单BOM' },
      { tool: 'mes_list_products',      label: '产品列表' },
      { tool: 'mes_list_boms',          label: 'BOM列表' },
      { tool: 'mes_list_warehouses',    label: '仓库列表' },
      { tool: 'mes_create_work_order',  label: '创建工单' },
      { tool: 'mes_update_work_order',  label: '更新工单' },
      { tool: 'mes_produce_product',    label: '汇报产出' },
      { tool: 'mes_use_bom_material',   label: '消耗物料' },
    ],
  },
  APS: {
    label: 'APS 高级计划排程',
    system: 'APS',
    sourceClass: 'pj-schema-source--erp',
    tools: [
      { tool: 'aps_list_machines',       label: '设备列表' },
      { tool: 'aps_get_machine',         label: '设备详情' },
      { tool: 'aps_list_employees',      label: '员工列表' },
      { tool: 'aps_list_orders',         label: '生产订单' },
      { tool: 'aps_get_order',           label: '订单详情' },
      { tool: 'aps_list_schedules',      label: '排程列表' },
      { tool: 'aps_list_operations',     label: '工序列表' },
      { tool: 'aps_create_order',        label: '创建订单' },
      { tool: 'aps_approve_order',       label: '审核订单' },
      { tool: 'aps_plan_order',          label: '规划工艺路线' },
      { tool: 'aps_generate_schedule',   label: '批量排产' },
      { tool: 'aps_confirm_schedule',    label: '确认排产' },
      { tool: 'aps_insert_schedule',     label: '插单排产' },
      { tool: 'aps_update_machine_status', label: '更新设备状态' },
      { tool: 'aps_report_production',   label: '报工' },
      { tool: 'aps_create_employee',     label: '新建员工' },
      { tool: 'aps_list_inspections',    label: '质检列表' },
      { tool: 'aps_list_defects',        label: '缺陷列表' },
      { tool: 'aps_list_lots',           label: '批次列表' },
    ],
  },
  TMS: {
    label: 'TMS 刀具管理',
    system: 'TMS',
    sourceClass: 'pj-schema-source--cmms',
    tools: [
      { tool: 'tms_list_tools',      label: '刀具列表' },
      { tool: 'tms_list_agv_vehicles', label: 'AGV车辆' },
      { tool: 'tms_list_dispatches', label: '派送任务' },
      { tool: 'tms_get_dashboard',   label: '仪表盘' },
      { tool: 'tms_checkout_tool',   label: '领用刀具' },
      { tool: 'tms_install_tool',    label: '安装刀具' },
      { tool: 'tms_return_tool',     label: '归还刀具' },
      { tool: 'tms_create_dispatch', label: '创建AGV派送' },
      { tool: 'tms_track_dispatch',  label: '追踪派送' },
    ],
  },
};

const SYS_ORDER = ['WMS', 'MES', 'APS', 'TMS'];

export default function SystemSettingsPage() {
  const [graphStats, setGraphStats] = useState<{ nodes: number; edges: number } | null>(null);
  const [connStatus, setConnStatus] = useState<'loading' | 'ok' | 'error'>('loading');
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  useEffect(() => {
    fetch(`${ONTOLOGY_API}/graph`)
      .then((r) => r.json())
      .then((data) => {
        setGraphStats({ nodes: data.nodes?.length ?? 0, edges: data.edges?.length ?? 0 });
        setConnStatus('ok');
      })
      .catch(() => setConnStatus('error'));
  }, []);

  const toggle = (sys: string) =>
    setExpanded((prev) => ({ ...prev, [sys]: !prev[sys] }));

  const totalTools = SYS_ORDER.reduce((s, k) => s + MCP_TOOLS[k].tools.length, 0);

  return (
    <PageTransition>
      <div className="pj-page-shell">

        {/* ── Hero 卡 ── */}
        <div className="pj-settings-metrics">

            <div className="pj-settings-metric pj-settings-metric--blue">
              <div className="pj-settings-metric-copy">
                <div className="pj-settings-metric-num">
                  {connStatus === 'loading' ? '—' : graphStats?.nodes ?? '—'}
                </div>
                <div className="pj-settings-metric-label">图谱节点</div>
                <div className="pj-settings-metric-sub">知识图谱对象类型</div>
              </div>
              <div className="pj-settings-metric-ring">
                <svg viewBox="0 0 60 60">
                  <circle className="pj-ring-track" cx="30" cy="30" r="24"/>
                  <circle className="pj-ring-fill pj-ring-fill--blue" cx="30" cy="30" r="24"
                    strokeDasharray="150.8" strokeDashoffset="42"/>
                </svg>
                <div className="pj-ring-center pj-ring-center--blue">72%</div>
              </div>
            </div>

            <div className="pj-settings-metric pj-settings-metric--purple">
              <div className="pj-settings-metric-copy">
                <div className="pj-settings-metric-num">
                  {connStatus === 'loading' ? '—' : graphStats?.edges ?? '—'}
                </div>
                <div className="pj-settings-metric-label">图谱关系</div>
                <div className="pj-settings-metric-sub">对象间关联边</div>
              </div>
              <div className="pj-settings-metric-ring">
                <svg viewBox="0 0 60 60">
                  <circle className="pj-ring-track" cx="30" cy="30" r="24"/>
                  <circle className="pj-ring-fill pj-ring-fill--purple" cx="30" cy="30" r="24"
                    strokeDasharray="150.8" strokeDashoffset="23"/>
                </svg>
                <div className="pj-ring-center pj-ring-center--purple">85%</div>
              </div>
            </div>

            <div className="pj-settings-metric pj-settings-metric--green">
              <div className="pj-settings-metric-copy">
                <div className="pj-settings-metric-num">{totalTools}</div>
                <div className="pj-settings-metric-label">MCP 工具</div>
                <div className="pj-settings-metric-sub">{SYS_ORDER.length} 个系统已注册</div>
              </div>
              <div className="pj-settings-metric-ring">
                <svg viewBox="0 0 60 60">
                  <circle className="pj-ring-track" cx="30" cy="30" r="24"/>
                  <circle className="pj-ring-fill pj-ring-fill--green" cx="30" cy="30" r="24"
                    strokeDasharray="150.8" strokeDashoffset="0"/>
                </svg>
                <div className="pj-ring-center pj-ring-center--green">100%</div>
              </div>
            </div>

            <div className={`pj-settings-metric ${connStatus === 'ok' ? 'pj-settings-metric--ok' : connStatus === 'error' ? 'pj-settings-metric--error' : 'pj-settings-metric--gray'}`}>
              <div className="pj-settings-metric-copy">
                <div className={`pj-settings-metric-num pj-settings-metric-num--sm ${connStatus === 'ok' ? 'pj-settings-metric-num--green' : connStatus === 'error' ? 'pj-settings-metric-num--red' : ''}`}>
                  {connStatus === 'loading' ? '检测中' : connStatus === 'ok' ? '已连接' : '连接失败'}
                </div>
                <div className="pj-settings-metric-label">连接状态</div>
                <div className="pj-settings-metric-sub">Neo4j 图谱数据库</div>
              </div>
              <div className="pj-settings-metric-ring">
                <svg viewBox="0 0 60 60">
                  <circle className="pj-ring-track" cx="30" cy="30" r="24"/>
                  <circle className={`pj-ring-fill ${connStatus === 'ok' ? 'pj-ring-fill--green' : connStatus === 'error' ? 'pj-ring-fill--red' : 'pj-ring-fill--gray'}`}
                    cx="30" cy="30" r="24"
                    strokeDasharray="150.8"
                    strokeDashoffset={connStatus === 'ok' ? 0 : connStatus === 'error' ? 113 : 150}
                  />
                </svg>
                <div className={`pj-ring-center ${connStatus === 'ok' ? 'pj-ring-center--green' : connStatus === 'error' ? 'pj-ring-center--red' : 'pj-ring-center--gray'}`}>
                  {connStatus === 'ok' ? '✓' : connStatus === 'error' ? '✕' : '…'}
                </div>
              </div>
            </div>

          </div>

        {/* ── 本体模型 ── */}
        <section className="pj-page-card pj-settings-section">
          <div className="pj-settings-section-head">
            <div>
              <h2 className="pj-settings-section-title">
                <span className="pj-settings-section-bar pj-settings-section-bar--blue" />
                本体模型
              </h2>
              <p className="pj-settings-section-desc">
                {connStatus === 'loading'
                  ? '正在检测连接状态…'
                  : connStatus === 'ok'
                    ? `已连接 Neo4j 图谱数据库，共 ${graphStats?.nodes ?? 0} 个节点、${graphStats?.edges ?? 0} 条关系`
                    : '本体数据库连接失败，请检查后端服务'}
              </p>
            </div>
            <div className={`pj-settings-conn-badge ${connStatus === 'ok' ? 'pj-settings-conn-badge--ok' : connStatus === 'error' ? 'pj-settings-conn-badge--error' : 'pj-settings-conn-badge--loading'}`}>
              {connStatus === 'ok' ? <CheckCircle2 size={12} /> : connStatus === 'error' ? <AlertCircle size={12} /> : <RefreshCw size={12} />}
              {connStatus === 'loading' ? '检测中' : connStatus === 'ok' ? 'Neo4j 在线' : '离线'}
            </div>
          </div>

          <div className="pj-settings-upload-zone">
            <div className="pj-settings-upload-icon-wrap">
              <Box size={28} />
            </div>
            <p className="pj-settings-upload-text">拖拽或点击上传本体模型 CSV 文件</p>
            <p className="pj-settings-upload-hint">支持 .csv、.json 格式，最大 10MB</p>
          </div>
        </section>

        {/* ── MCP 工具接口 ── */}
        <section className="pj-page-card pj-settings-section">
          <div className="pj-settings-section-head">
            <div>
              <h2 className="pj-settings-section-title">
                <span className="pj-settings-section-bar pj-settings-section-bar--purple" />
                MCP 工具接口
              </h2>
              <p className="pj-settings-section-desc">
                共 {SYS_ORDER.length} 个系统、{totalTools} 个工具已注册
              </p>
            </div>
            <div className="pj-settings-sys-badges" style={{ alignSelf: 'center' }}>
              {SYS_ORDER.map((s) => (
                <span key={s} className={`pj-schema-source ${MCP_TOOLS[s].sourceClass}`}>{s}</span>
              ))}
            </div>
          </div>

          <div className="pj-settings-mcp-list">
            {SYS_ORDER.map((sys) => {
              const info = MCP_TOOLS[sys];
              const isOpen = !!expanded[sys];
              return (
                <div key={sys} className={`pj-settings-mcp-item${isOpen ? ' is-open' : ''}`}>
                  <button
                    type="button"
                    className="pj-settings-mcp-header"
                    onClick={() => toggle(sys)}
                  >
                    <span className={`pj-schema-source ${info.sourceClass}`}>{info.system}</span>
                    <span className="pj-settings-mcp-label">{info.label}</span>
                    <span className="pj-settings-mcp-count">{info.tools.length} 个</span>
                    {isOpen
                      ? <ChevronDown size={14} className="pj-settings-mcp-chevron" />
                      : <ChevronRight size={14} className="pj-settings-mcp-chevron" />}
                  </button>

                  {isOpen && (
                    <div className="pj-settings-mcp-body">
                      <table className="pj-settings-tool-table">
                        <thead>
                          <tr>
                            <th>工具名称</th>
                            <th>Tool ID</th>
                          </tr>
                        </thead>
                        <tbody>
                          {info.tools.map((t) => (
                            <tr key={t.tool}>
                              <td>{t.label}</td>
                              <td className="pj-schema-mono">{t.tool}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>

      </div>
    </PageTransition>
  );
}
