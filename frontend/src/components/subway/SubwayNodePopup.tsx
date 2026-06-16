import React from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, ExternalLink, CheckCircle2, Clock, CircleDashed } from 'lucide-react';
import { SubwayNode } from '@/types/app';

interface SubwayNodePopupProps {
  node: SubwayNode | null;
  onClose: () => void;
  position: { x: number; y: number };
}

export const SubwayNodePopup: React.FC<SubwayNodePopupProps> = ({ node, onClose, position }) => {
  return (
    <AnimatePresence>
      {node && (
        <motion.div
          initial={{ opacity: 0, scale: 0.9, y: 10 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.9, y: 10 }}
          transition={{ type: 'spring', stiffness: 300, damping: 25 }}
          className="absolute z-50 glass-popup p-4 w-64 shadow-2xl"
          style={{
            left: position.x,
            top: position.y,
            transform: 'translate(-50%, -100%)',
            marginTop: '-20px',
          }}
        >
          <div className="flex justify-between items-start mb-3">
            <div className="flex flex-col">
              <span className="text-xs text-slate-500 font-medium tracking-wider uppercase mb-1">
                {node.system}
              </span>
              <h3 className="text-sm font-semibold text-slate-800">{node.label}</h3>
            </div>
            <button
              onClick={onClose}
              className="text-slate-500 hover:text-[#0066CC] transition-colors p-1 rounded-full hover:bg-[rgba(0,102,204,0.08)]"
            >
              <X size={14} />
            </button>
          </div>

          <div className="space-y-3">
            <div className="flex items-center gap-2 text-xs">
              {node.status === 'completed' && (
                <>
                   <CheckCircle2 size={14} className="text-[#0066CC]" />
                   <span className="text-[#0066CC]">已完成 (Completed)</span>
                </>
              )}
              {node.status === 'in-progress' && (
                <>
                  <Clock size={14} className="text-blue-400" />
                  <span className="text-blue-400">进行中 (In Progress)</span>
                </>
              )}
              {node.status === 'pending' && (
                <>
                  <CircleDashed size={14} className="text-gray-500" />
                  <span className="text-slate-500">待处理 (Pending)</span>
                </>
              )}
            </div>

            {node.externalUrl && (
              <div className="pt-3 border-t border-[rgba(28,102,196,0.1)]">
                <a
                  href={node.externalUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center justify-between w-full px-3 py-2 bg-[rgba(0,102,204,0.05)] hover:bg-[rgba(0,102,204,0.08)] rounded-lg text-xs text-[#0066CC] transition-colors group"
                >
                  <span className="truncate mr-2">打开外部系统链接</span>
                  <ExternalLink size={14} className="group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-transform" />
                </a>
              </div>
            )}
          </div>
          
          <div 
            className="absolute left-1/2 bottom-0 w-3 h-3 bg-white/95 border-b border-r border-[rgba(28,102,196,0.1)] transform -translate-x-1/2 translate-y-1/2 rotate-45"
          />
        </motion.div>
      )}
    </AnimatePresence>
  );
};
