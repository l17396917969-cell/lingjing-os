import React from 'react';
import { motion } from 'framer-motion';
import { EventInstance } from '@/types/app';

const priorityConfig = {
  high: { label: '高', className: 'bg-red-100 text-red-600' },
  medium: { label: '中', className: 'bg-amber-100 text-amber-600' },
  low: { label: '低', className: 'bg-green-100 text-green-600' },
};

function relativeTime(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return '刚刚';
  if (mins < 60) return `${mins}分钟前`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}小时前`;
  return `${Math.floor(hours / 24)}天前`;
}

interface EventInstanceListProps {
  events: EventInstance[];
  selectedEventId: string | null;
  onSelectEvent: (id: string) => void;
  appColor: string;
}

const containerVariants = {
  hidden: { opacity: 0 },
  show: { opacity: 1, transition: { staggerChildren: 0.06 } },
};

const itemVariants = {
  hidden: { opacity: 0, x: -16 },
  show: { opacity: 1, x: 0 },
};

export const EventInstanceList: React.FC<EventInstanceListProps> = ({
  events,
  selectedEventId,
  onSelectEvent,
  appColor,
}) => {
  return (
    <motion.div
      variants={containerVariants}
      initial="hidden"
      animate="show"
      className="flex flex-col gap-2 overflow-y-auto pr-1"
    >
      {events.map((evt) => {
        const completed = evt.subwayMap.nodes.filter((n) => n.status === 'completed').length;
        const total = evt.subwayMap.nodes.length;
        const isSelected = evt.id === selectedEventId;
        const p = priorityConfig[evt.priority];

        return (
          <motion.div
            key={evt.id}
            variants={itemVariants}
            whileHover={{ x: 4 }}
            onClick={() => onSelectEvent(evt.id)}
            className={`glass-popup p-4 cursor-pointer transition-all border-l-4 ${
              isSelected
                ? `border-${appColor}-400 bg-[rgba(0,102,204,0.06)]`
                : 'border-transparent'
            }`}
            style={isSelected ? { borderLeftColor: `var(--tw-${appColor}, #0066CC)` } : undefined}
          >
            <div className="flex items-start justify-between gap-2">
              <h3 className="text-sm font-medium text-slate-800 leading-tight flex-1">
                {evt.title}
              </h3>
              <span className={`text-[10px] px-1.5 py-0.5 rounded-full font-medium flex-shrink-0 ${p.className}`}>
                {p.label}
              </span>
            </div>
            <div className="flex items-center justify-between mt-2 text-xs text-slate-400">
              <span>{relativeTime(evt.timestamp)}</span>
              <span className="text-[#0066CC]">
                {completed}/{total} 步骤
              </span>
            </div>
          </motion.div>
        );
      })}
    </motion.div>
  );
};
