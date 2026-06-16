import React from 'react';
import type { ProgressBlock } from './types';

interface Props {
  block: ProgressBlock;
}

export const RichProgress: React.FC<Props> = ({ block }) => {
  return (
    <div className="pj-rich-progress">
      <div className="pj-rich-progress-head">
        <span className="pj-rich-progress-title">{block.title}</span>
      </div>
      <div className="pj-rich-progress-body">
        {block.items.map((item, i) => {
          const pct = Math.min(100, Math.max(0, (item.current / item.max) * 100));
          const thresholdPct = item.threshold !== undefined ? (item.threshold / item.max) * 100 : undefined;
          const isLow = item.threshold !== undefined && item.current < item.threshold;
          const tone = isLow ? (item.current === 0 ? 'danger' : 'warn') : 'ok';

          return (
            <div key={i} className="pj-rich-progress-item">
              <div className="pj-rich-progress-row">
                <span className="pj-rich-progress-label">{item.label}</span>
                <span className={`pj-rich-progress-num pj-rich-progress-num--${tone}`}>
                  {item.current} / {item.max}
                </span>
              </div>
              <div className="pj-rich-progress-bar">
                <div className={`pj-rich-progress-fill pj-rich-progress-fill--${tone}`} style={{ width: `${pct}%` }} />
                {thresholdPct !== undefined && (
                  <div
                    className="pj-rich-progress-threshold"
                    style={{ left: `${Math.min(thresholdPct, 100)}%` }}
                    title={`安全线: ${item.threshold}`}
                  />
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
