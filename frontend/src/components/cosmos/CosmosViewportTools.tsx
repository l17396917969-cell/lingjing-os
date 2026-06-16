import { Maximize2, ZoomIn, ZoomOut, RotateCcw, Tag } from 'lucide-react';

interface Props {
  onCenter: () => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onFullscreen: () => void;
  showEdgeLabels: boolean;
  onToggleEdgeLabels: () => void;
}

export default function CosmosViewportTools({
  onCenter,
  onZoomIn,
  onZoomOut,
  onFullscreen,
  showEdgeLabels,
  onToggleEdgeLabels,
}: Props) {
  return (
    <div className="pj-cosmos-viewport-tools" aria-label="视图工具">
      <button
        type="button"
        className="pj-cosmos-vt-btn"
        onClick={onCenter}
        title="居中重置"
        aria-label="居中重置"
      >
        <RotateCcw size={14} />
      </button>
      <button
        type="button"
        className="pj-cosmos-vt-btn"
        onClick={onZoomIn}
        title="放大"
        aria-label="放大"
      >
        <ZoomIn size={14} />
      </button>
      <button
        type="button"
        className="pj-cosmos-vt-btn"
        onClick={onZoomOut}
        title="缩小"
        aria-label="缩小"
      >
        <ZoomOut size={14} />
      </button>
      <button
        type="button"
        className={`pj-cosmos-vt-btn ${showEdgeLabels ? 'is-active' : ''}`}
        onClick={onToggleEdgeLabels}
        title={showEdgeLabels ? '隐藏边名' : '显示边名'}
        aria-label="切换边名显示"
        aria-pressed={showEdgeLabels}
      >
        <Tag size={14} />
      </button>
      <button
        type="button"
        className="pj-cosmos-vt-btn"
        onClick={onFullscreen}
        title="全屏"
        aria-label="全屏"
      >
        <Maximize2 size={14} />
      </button>
    </div>
  );
}
