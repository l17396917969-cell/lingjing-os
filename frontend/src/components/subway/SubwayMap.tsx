import React, { useState } from 'react';
import type { SubwayNode } from '@/types/app';
import { SubwayNodePopup } from './SubwayNodePopup';

interface SubwayMapProps {
  nodes: SubwayNode[];
  onNodeClick?: (node: SubwayNode) => void;
}

export const SubwayMap: React.FC<SubwayMapProps> = ({ nodes, onNodeClick }) => {
  const [activeNode, setActiveNode] = useState<SubwayNode | null>(null);
  const [popupPosition, setPopupPosition] = useState({ x: 0, y: 0 });

  if (!nodes || nodes.length === 0) return null;

  const handleNodeClick = (node: SubwayNode, e: React.MouseEvent) => {
    onNodeClick?.(node);
    if (!node.externalUrl) return;
    if (activeNode?.id === node.id) {
      setActiveNode(null);
    } else {
      const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
      setPopupPosition({ x: rect.left + rect.width / 2, y: rect.top });
      setActiveNode(node);
    }
  };

  return (
    <div className="pj-subway">
      {nodes.map((node, i) => {
        const isCompleted = node.status === 'completed';
        const isActive = node.status === 'in-progress';
        const isLast = i === nodes.length - 1;

        return (
          <React.Fragment key={node.id}>
            {/* Node column */}
            <div className="pj-subway__node-col">
              {/* Dot */}
              <button
                className={[
                  'pj-subway__dot',
                  isCompleted ? 'pj-subway__dot--done' : '',
                  isActive    ? 'pj-subway__dot--active' : '',
                  !isCompleted && !isActive ? 'pj-subway__dot--pending' : '',
                  node.externalUrl ? 'pj-subway__dot--clickable' : '',
                ].filter(Boolean).join(' ')}
                onClick={(e) => handleNodeClick(node, e)}
                tabIndex={node.externalUrl ? 0 : -1}
                aria-label={node.label}
              >
                {isCompleted && (
                  <svg viewBox="0 0 10 10" className="pj-subway__check">
                    <polyline points="1.5,5 4,7.5 8.5,2.5" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                )}
                {isActive && <span className="pj-subway__pulse" />}
              </button>

              {/* Label row */}
              <div className="pj-subway__label-col">
                <span className={`pj-subway__step-name ${isActive ? 'pj-subway__step-name--active' : ''} ${isCompleted ? 'pj-subway__step-name--done' : ''}`}>
                  {node.label}
                </span>
                <span className={`pj-subway__system ${isCompleted ? 'pj-subway__system--done' : ''}`}>
                  {node.system}
                </span>
              </div>
            </div>

            {/* Connector */}
            {!isLast && (
              <div className={[
                'pj-subway__connector',
                isCompleted ? 'pj-subway__connector--done' : '',
                isActive    ? 'pj-subway__connector--active' : '',
              ].filter(Boolean).join(' ')} />
            )}
          </React.Fragment>
        );
      })}

      <SubwayNodePopup
        node={activeNode}
        onClose={() => setActiveNode(null)}
        position={popupPosition}
      />
    </div>
  );
};
