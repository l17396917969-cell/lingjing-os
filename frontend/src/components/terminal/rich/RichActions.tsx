import React from 'react';
import type { ActionButtonsBlock } from './types';

interface Props {
  block: ActionButtonsBlock;
  onAction?: (tool: string, args: Record<string, unknown>, label: string) => void;
}

export const RichActions: React.FC<Props> = ({ block, onAction }) => {
  return (
    <div className="pj-rich-actions">
      {block.actions.map((action, i) => (
        <button
          key={i}
          type="button"
          onClick={() => onAction?.(action.tool, action.args, action.label)}
          className={`pj-rich-action-btn pj-rich-action-btn--${action.variant || 'primary'}`}
        >
          {action.label}
        </button>
      ))}
    </div>
  );
};
