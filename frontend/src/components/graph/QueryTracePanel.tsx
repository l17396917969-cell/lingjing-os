import { motion, AnimatePresence } from 'framer-motion';
import { Database, Search, ArrowRight, CheckCircle, AlertCircle, Loader2, X } from 'lucide-react';
import type { OntologyQueryResult, QueryTraceStep } from '@/hooks/useOntologyGraph';

interface QueryTracePanelProps {
  result: OntologyQueryResult | null;
  querying: boolean;
  onClose: () => void;
}

const stepIcons: Record<string, typeof Database> = {
  neo4j_lookup: Database,
  ontology_resolved: Search,
  mcp_call: ArrowRight,
  mcp_result: CheckCircle,
  mcp_error: AlertCircle,
};

function StepIcon({ action }: { action: string }) {
  const Icon = stepIcons[action] ?? ArrowRight;
  return <Icon className="w-4 h-4 flex-shrink-0" />;
}

export default function QueryTracePanel({ result, querying, onClose }: QueryTracePanelProps) {
  if (!result && !querying) return null;

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0, x: 20 }}
        animate={{ opacity: 1, x: 0 }}
        exit={{ opacity: 0, x: 20 }}
        className="absolute top-3 right-3 z-20 w-80 max-h-[calc(100%-24px)] glass-popup rounded-xl shadow-lg overflow-hidden flex flex-col"
      >
        <div className="flex items-center justify-between px-4 py-3 border-b border-[rgba(28,102,196,0.1)]">
          <h3 className="text-sm font-semibold text-slate-800">
            {querying ? '查询中...' : '查询追踪'}
          </h3>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600 transition-colors">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-2">
          {querying && !result && (
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <Loader2 className="w-4 h-4 animate-spin text-[#0066CC]" />
              正在通过本体查询实例数据...
            </div>
          )}

          {result?.query_trace.map((step: QueryTraceStep) => (
            <motion.div
              key={step.step}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: step.step * 0.1 }}
              className={`flex items-start gap-2 text-xs p-2 rounded-lg ${
                step.action === 'mcp_error'
                  ? 'bg-red-50 text-red-700'
                  : step.action === 'mcp_result'
                    ? 'bg-green-50 text-green-700'
                    : 'bg-[rgba(0,102,204,0.04)] text-slate-600'
              }`}
            >
              <StepIcon action={step.action} />
              <div className="flex-1 min-w-0">
                <div className="font-medium">步骤 {step.step}</div>
                <div className="mt-0.5 break-words">{step.description}</div>
                {step.mcp_tool && (
                  <div className="mt-0.5 text-[10px] font-mono text-[#0066CC]">
                    tool: {step.mcp_tool}
                  </div>
                )}
              </div>
            </motion.div>
          ))}

          {result?.object_type && (
            <div className="mt-3 p-3 rounded-lg border border-[rgba(28,102,196,0.15)] bg-white/80">
              <div className="text-xs font-semibold text-slate-800 mb-1">
                {result.object_type.display_name}
              </div>
              <div className="text-[10px] text-slate-500">
                {result.object_type.source_system} · {result.object_type.mcp_tool || '无MCP工具'}
              </div>
            </div>
          )}

          {result?.instances && result.instances.length > 0 && (
            <div className="mt-2">
              <div className="text-xs font-medium text-slate-600 mb-1">
                实例数据 ({result.instances.length} 条)
              </div>
              <div className="space-y-1 max-h-48 overflow-y-auto">
                {result.instances.slice(0, 10).map((inst, i) => (
                  <div key={i} className="text-[11px] p-2 rounded-lg bg-[rgba(28,102,196,0.04)] text-slate-600">
                    <div className="font-medium text-slate-800">
                      {(inst as Record<string, unknown>).name as string || (inst as Record<string, unknown>).ref as string || `#${(inst as Record<string, unknown>).id}`}
                    </div>
                    {Object.entries(inst as Record<string, unknown>)
                      .filter(([k]) => !['name', 'ref', 'id', 'description'].includes(k))
                      .slice(0, 3)
                      .map(([k, v]) => (
                        <span key={k} className="inline-block mr-2">
                          <span className="text-slate-400">{k}:</span> {String(v)}
                        </span>
                      ))}
                  </div>
                ))}
                {result.instances.length > 10 && (
                  <div className="text-[10px] text-slate-400 text-center">
                    ...还有 {result.instances.length - 10} 条
                  </div>
                )}
              </div>
            </div>
          )}

          {result?.error && (
            <div className="mt-2 text-xs text-red-600 p-2 bg-red-50 rounded-lg">
              {result.error}
            </div>
          )}
        </div>
      </motion.div>
    </AnimatePresence>
  );
}
