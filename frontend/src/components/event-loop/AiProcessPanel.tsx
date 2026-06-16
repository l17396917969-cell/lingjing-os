import React, { useState } from 'react';
import { ChevronDown, ChevronUp, Play } from 'lucide-react';
import { ProcessLog } from './ProcessLog';
import { ActionBar } from './ActionBar';
import type { UseProcessLogReturn } from '@/hooks/useProcessLog';
import type { EventAction } from '@/config/eventActions';
import type { EventInstance } from '@/types/app';

interface AiProcessPanelProps {
  event: EventInstance;
  actions: EventAction[];
  processLog: UseProcessLogReturn;
  ontologyNode?: string;
  onStartProcess?: () => void;
}

export const AiProcessPanel: React.FC<AiProcessPanelProps> = ({
  event,
  actions,
  processLog,
  ontologyNode,
  onStartProcess,
}) => {
  const [explainerOpen, setExplainerOpen] = useState(false);
  const { entries, sseStatus } = processLog;

  const isUnconfigured = sseStatus === 'unconfigured';
  const isStreaming = sseStatus === 'streaming';
  const canStart = !isStreaming && sseStatus !== 'connecting';

  return (
    <div className="pj-el-ai-panel-inner">

      {/* 流程说明（折叠） */}
      <div className="pj-el-explainer">
        <button className="pj-el-explainer__toggle" onClick={() => setExplainerOpen((v) => !v)}>
          <span>AI 探索流程说明</span>
          {explainerOpen
            ? <ChevronUp size={13} style={{ flexShrink: 0 }} />
            : <ChevronDown size={13} style={{ flexShrink: 0 }} />}
        </button>
        {explainerOpen && (
          <div className="pj-el-explainer__body">
            <p>
              从{ontologyNode ? <>种子节点 <strong>{ontologyNode}</strong></> : '事件'}
              出发，AI 将沿知识图谱关系逐步探索：
            </p>
            <ol className="pj-el-explainer__steps">
              <li>识别受影响的关联实体</li>
              <li>调用 MES / WMS 双 Agent 查询实时数据</li>
              <li>综合推理，输出可执行建议</li>
            </ol>
          </div>
        )}
      </div>

      {/* 日志区 */}
      <div className="pj-el-log-area">
        <div className="pj-el-log-area__header">
          <span className="pj-el-log-area__title">处理日志</span>
          {isStreaming && <span className="pj-el-log-area__live">实时</span>}
        </div>
        <div className="pj-el-log-area__scroll">
          <ProcessLog entries={entries} sseStatus={sseStatus} />
        </div>
      </div>

      {/* 开始处理 */}
      <div className="pj-el-start-row">
        <button
          className="btn btn-primary btn-sm pj-el-start-btn"
          disabled={isUnconfigured || !canStart}
          onClick={onStartProcess}
          title={isUnconfigured ? '需要配置 ARK_API_KEY' : ''}
        >
          <Play size={13} />
          <span>{isStreaming ? '处理中...' : '开始处理'}</span>
        </button>
        {isUnconfigured && (
          <p className="pj-el-start-hint">LLM 未配置，暂不可用</p>
        )}
      </div>

      {/* 操作按钮 */}
      {actions.length > 0 && (
        <div className="pj-el-actions-section">
          <ActionBar actions={actions} event={event} disabled={isStreaming} />
        </div>
      )}
    </div>
  );
};
