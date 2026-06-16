import React from 'react';
import type { RichBlock } from './types';
import { RichTable } from './RichTable';
import { RichChart } from './RichChart';
import { RichProgress } from './RichProgress';
import { RichCards } from './RichCards';
import { RichActions } from './RichActions';

interface Props {
  blocks: RichBlock[];
  onAction?: (tool: string, args: Record<string, unknown>, label: string) => void;
}

export const RichBlockRenderer: React.FC<Props> = ({ blocks, onAction }) => {
  if (!blocks || blocks.length === 0) return null;

  return (
    <div className="pj-rich-blocks">
      {blocks.map((block, i) => {
        switch (block.type) {
          case 'table':
            return <RichTable key={i} block={block} />;
          case 'chart':
            return <RichChart key={i} block={block} />;
          case 'progress':
            return <RichProgress key={i} block={block} />;
          case 'cards':
            return <RichCards key={i} block={block} />;
          case 'action_buttons':
            return <RichActions key={i} block={block} onAction={onAction} />;
          default:
            return null;
        }
      })}
    </div>
  );
};
