import React from 'react';
import type { CardsBlock } from './types';

interface Props {
  block: CardsBlock;
}

export const RichCards: React.FC<Props> = ({ block }) => {
  return (
    <div className="pj-rich-cards">
      <div className="pj-rich-cards-head">
        <span className="pj-rich-cards-title">{block.title}</span>
      </div>
      <div className="pj-rich-cards-body">
        {block.items.map((item) => {
          const tone = item.statusColor === 'red' ? 'danger'
            : item.statusColor === 'amber' ? 'warn'
            : item.statusColor === 'green' ? 'ok'
            : 'normal';
          return (
            <div key={item.id} className="pj-rich-card-item">
              <div className="pj-rich-card-row">
                <span className="pj-rich-card-title-text">{item.title}</span>
                <span className={`pj-rich-card-status pj-rich-card-status--${tone}`}>{item.status}</span>
              </div>
              {item.subtitle && <div className="pj-rich-card-subtitle">{item.subtitle}</div>}
              <div className="pj-rich-card-fields">
                {Object.entries(item.fields).map(([key, val]) => (
                  <span key={key} className="pj-rich-card-field">
                    <span className="pj-rich-card-field-key">{key}:</span>{' '}
                    <span className="pj-rich-card-field-val">{val}</span>
                  </span>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
