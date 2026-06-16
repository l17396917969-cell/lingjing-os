import React, { useState } from 'react';
import { ChevronUp, ChevronDown } from 'lucide-react';
import type { SubwayNode } from '@/types/app';
import { SubwayMap } from '@/components/subway/SubwayMap';

interface EventWorkbenchLayoutProps {
  graphPanel: React.ReactNode;
  aiPanel: React.ReactNode;
  subwayNodes: SubwayNode[];
}

const STATUS_DOT: Record<SubwayNode['status'], string> = {
  completed: 'pj-el-progress-dot--done',
  'in-progress': 'pj-el-progress-dot--active',
  pending: 'pj-el-progress-dot--pending',
};

export const EventWorkbenchLayout: React.FC<EventWorkbenchLayoutProps> = ({
  graphPanel,
  aiPanel,
  subwayNodes,
}) => {
  const [expanded, setExpanded] = useState(false);

  const completed = subwayNodes.filter((n) => n.status === 'completed').length;
  const total = subwayNodes.length;

  return (
    <div className="pj-el-canvas">
      {/* Full-bleed graph */}
      <div className="pj-el-canvas__graph">{graphPanel}</div>

      {/* Floating AI panel — top-right */}
      <div className="pj-el-float-ai">
        {aiPanel}
      </div>

      {/* Floating SubwayMap — bottom */}
      <div className={`pj-el-float-subway ${expanded ? 'pj-el-float-subway--expanded' : ''}`}>
        <button
          className="pj-el-subway-toggle"
          onClick={() => setExpanded((v) => !v)}
        >
          <div className="pj-el-progress-dots">
            {subwayNodes.map((n) => (
              <span
                key={n.id}
                className={`pj-el-progress-dot ${STATUS_DOT[n.status]}`}
                title={n.label}
              />
            ))}
          </div>
          <span className="pj-el-progress-label">
            已完成 {completed}/{total} 步骤
          </span>
          {expanded
            ? <ChevronDown className="pj-el-subway-chevron" />
            : <ChevronUp className="pj-el-subway-chevron" />}
        </button>

        {expanded && (
          <div className="pj-el-subway-content">
            <SubwayMap nodes={subwayNodes} />
          </div>
        )}
      </div>
    </div>
  );
};
