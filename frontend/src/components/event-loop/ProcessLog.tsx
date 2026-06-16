import React from 'react';
import type { ProcessLogEntry } from '@/hooks/useProcessLog';
import type { SseStatus } from '@/hooks/useProcessLog';

const TYPE_CLASS: Record<ProcessLogEntry['type'], string> = {
  info: 'pj-el-log-entry--info',
  success: 'pj-el-log-entry--success',
  warning: 'pj-el-log-entry--warning',
  error: 'pj-el-log-entry--error',
  agent: 'pj-el-log-entry--agent',
};

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

interface ProcessLogProps {
  entries: ProcessLogEntry[];
  sseStatus: SseStatus;
}

export const ProcessLog: React.FC<ProcessLogProps> = ({ entries, sseStatus }) => {
  if (sseStatus === 'unconfigured') {
    return (
      <div className="pj-el-log-unconfigured">
        <span className="pj-el-log-unconfigured__icon">⚙</span>
        <p>LLM 未配置，AI 处理功能暂不可用</p>
        <p className="pj-el-log-unconfigured__hint">
          配置 ARK_API_KEY 后可接入实时处理日志
        </p>
      </div>
    );
  }

  if (entries.length === 0) {
    return (
      <div className="pj-el-log-idle">
        <p>点击「开始处理」启动 AI 分析</p>
      </div>
    );
  }

  return (
    <div className="pj-el-log-list">
      {entries.map((entry) => (
        <div
          key={entry.id}
          className={`pj-el-log-entry ${TYPE_CLASS[entry.type]}`}
        >
          <span className="pj-el-log-entry__time">{formatTime(entry.timestamp)}</span>
          {entry.agentId && (
            <span className="pj-el-log-entry__agent">{entry.agentId}</span>
          )}
          <span className="pj-el-log-entry__msg">{entry.message}</span>
        </div>
      ))}
      {sseStatus === 'streaming' && (
        <div className="pj-el-log-entry pj-el-log-entry--streaming">
          <span className="pj-el-log-streaming-dot" />
          <span>处理中...</span>
        </div>
      )}
    </div>
  );
};
