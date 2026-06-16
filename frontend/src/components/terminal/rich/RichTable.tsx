import React from 'react';
import type { TableBlock } from './types';

interface Props {
  block: TableBlock;
}

export const RichTable: React.FC<Props> = ({ block }) => {
  return (
    <div className="pj-rich-table">
      <div className="pj-rich-table-head">
        <span className="pj-rich-table-title">{block.title}</span>
      </div>
      <div className="pj-rich-table-scroll">
        <table className="pj-rich-table-grid">
          <thead>
            <tr>
              {block.columns.map((col, i) => (
                <th key={i}>{col}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {block.rows.map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td key={j}>{String(cell)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
