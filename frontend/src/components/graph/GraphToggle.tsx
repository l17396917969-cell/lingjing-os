import { motion } from 'framer-motion';
import type { GraphLayoutType } from './KnowledgeGraph';

export interface GraphViewConfig {
  layout: GraphLayoutType;
  clustering: boolean;
}

export type GraphViewId = 'classic' | 'classic-cluster' | 'radial' | 'tree' | 'hierarchy';

export const VIEW_CONFIGS: Record<GraphViewId, GraphViewConfig> = {
  'classic':         { layout: 'forceDirected2d', clustering: false },
  'classic-cluster': { layout: 'forceDirected2d', clustering: true },
  'radial':          { layout: 'radialOut2d',     clustering: false },
  'tree':            { layout: 'treeTd2d',        clustering: false },
  'hierarchy':       { layout: 'hierarchicalTd',  clustering: false },
};

const VIEW_OPTIONS: { id: GraphViewId; label: string }[] = [
  { id: 'classic',         label: '经典' },
  { id: 'classic-cluster', label: '聚类' },
  { id: 'radial',          label: '径向' },
  { id: 'tree',            label: '树形' },
  { id: 'hierarchy',       label: '层次' },
];

interface GraphToggleProps {
  viewId: GraphViewId;
  onToggle: (viewId: GraphViewId) => void;
}

export default function GraphToggle({ viewId, onToggle }: GraphToggleProps) {
  return (
    <div className="pj-graph-toggle">
      {VIEW_OPTIONS.map(({ id, label }) => {
        const isActive = id === viewId;
        return (
          <button
            key={id}
            type="button"
            onClick={() => onToggle(id)}
            className={`pj-graph-toggle-btn${isActive ? ' is-active' : ''}`}
          >
            {isActive && (
              <motion.div
                layoutId="graph-layout-active"
                layout
                transition={{ type: 'spring', stiffness: 400, damping: 30 }}
                className="pj-graph-toggle-indicator"
              />
            )}
            <span style={{ position: 'relative', zIndex: 1 }}>{label}</span>
          </button>
        );
      })}
    </div>
  );
}
