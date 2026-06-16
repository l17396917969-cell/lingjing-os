import { motion, AnimatePresence } from 'framer-motion';
import { CheckCircle, Loader2, ChevronDown, ChevronUp } from 'lucide-react';
import { useState, useEffect } from 'react';
import type { StepItem } from '@/hooks/useIntentSubmit';

const AGENT_LABEL: Record<string, string> = {
  Orchestrator: '系统',
  MES: 'MES',
  WMS: 'WMS',
};

const STEP_LABEL: Record<string, string> = {
  intent_parse:   '意图理解',
  ontology_route: '路由决策',
  tool_call:      '查询数据',
  tool_result:    '数据返回',
  synthesis:      '生成结论',
  synthesis_done: '完成',
};

interface StepFlowProps {
  steps: StepItem[];
  isWorking: boolean;
}

export default function StepFlow({ steps, isWorking }: StepFlowProps) {
  const allDone = steps.length > 0 && steps.every(s => s.status === 'done');
  // 工作完成后自动折叠；working 期间默认展开
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => {
    if (allDone) setCollapsed(true);
    if (isWorking) setCollapsed(false);
  }, [allDone, isWorking]);

  if (steps.length === 0 && !isWorking) return null;

  // 折叠态：只显示 toggle 按钮
  if (collapsed) {
    return (
      <div className="pj-stepflow pj-stepflow--collapsed">
        <button
          type="button"
          className="pj-stepflow-toggle"
          onClick={() => setCollapsed(false)}
        >
          <ChevronDown size={12} />
          <span>查看分析过程 ({steps.length} 步)</span>
        </button>
      </div>
    );
  }

  return (
    <div className="pj-stepflow">
      {allDone && (
        <button
          type="button"
          className="pj-stepflow-toggle"
          onClick={() => setCollapsed(true)}
        >
          <ChevronUp size={12} />
          <span>收起分析过程</span>
        </button>
      )}

      <div className="pj-stepflow-list">
        <AnimatePresence initial={false}>
          {steps.map(step => (
            <motion.div
              key={step.id}
              initial={{ opacity: 0, x: -8 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.18 }}
              className={`pj-stepflow-item pj-stepflow-item--${step.status}`}
            >
              <span className="pj-stepflow-icon">
                {step.status === 'active'
                  ? <Loader2 size={12} className="pj-stepflow-spin" />
                  : <CheckCircle size={12} />}
              </span>
              <span className="pj-stepflow-agent">
                {AGENT_LABEL[step.agent] ?? step.agent}
              </span>
              <span className="pj-stepflow-label">
                {STEP_LABEL[step.stepType] ?? step.label}
              </span>
              {step.detail && (
                <span className="pj-stepflow-detail">{step.detail.slice(0, 40)}</span>
              )}
            </motion.div>
          ))}
        </AnimatePresence>

        {isWorking && steps.length === 0 && (
          <div className="pj-stepflow-item pj-stepflow-item--active">
            <Loader2 size={12} className="pj-stepflow-spin" />
            <span className="pj-stepflow-label">正在分析…</span>
          </div>
        )}
      </div>
    </div>
  );
}
