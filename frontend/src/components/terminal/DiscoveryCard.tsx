import React from 'react';
import { motion, AnimatePresence } from 'framer-motion';

interface DiscoveryCardProps {
  title: string;
  description: string;
  confidence: string;
  cypherQuery: string;
  onConfirm: () => void;
  onDiscard: () => void;
  onReset?: () => void;
}

export const DiscoveryCard: React.FC<DiscoveryCardProps> = ({
  title,
  description,
  confidence,
  cypherQuery,
  onConfirm,
  onDiscard,
  onReset,
}) => {
  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0, scale: 0.8, y: 20 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.5, ease: 'easeOut' }}
        className="glass-panel p-6 mt-8 border-[rgba(0,102,204,0.2)] shadow-[0_0_20px_rgba(0,102,204,0.1)] relative overflow-hidden"
      >
        <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-transparent via-[#0066CC] to-transparent opacity-50" />

        <div className="flex justify-between items-start mb-4">
          <div>
            <h3 className="text-xl font-bold text-[#0066CC] flex items-center gap-2">
              <span className="text-2xl">⚡</span> {title}
            </h3>
            <p className="text-slate-600 mt-2">{description}</p>
          </div>
          <div className="text-right">
            <div className="text-xs text-slate-500 uppercase tracking-wider">Confidence</div>
            <div className="text-[#D97706] font-mono text-lg">{confidence}</div>
          </div>
        </div>

        <div className="bg-[rgba(28,102,196,0.04)] rounded-lg p-3 mb-6 border border-[rgba(28,102,196,0.15)]">
          <div className="text-xs text-slate-500 mb-1 font-mono">GENERATED_CYPHER</div>
          <pre className="text-[#00A383] font-mono text-xs whitespace-pre-wrap break-words">
            {cypherQuery}
          </pre>
        </div>

        <div className="flex justify-end gap-3">
          <button
            onClick={onDiscard}
            className="bg-[rgba(100,116,139,0.08)] text-slate-500 border border-[rgba(100,116,139,0.2)] hover:bg-[rgba(100,116,139,0.15)] px-6 py-2 rounded-xl transition-colors duration-200 font-medium"
          >
            放弃
          </button>
          {onReset && (
            <button
              onClick={onReset}
              className="bg-[rgba(100,116,139,0.08)] text-slate-600 border border-[rgba(100,116,139,0.2)] hover:bg-[rgba(100,116,139,0.15)] px-6 py-2 rounded-xl transition-colors duration-200 font-medium"
            >
              重新发现
            </button>
          )}
          <button
            onClick={onConfirm}
            className="bg-[rgba(0,102,204,0.1)] text-[#0066CC] border border-[rgba(0,102,204,0.2)] hover:bg-[rgba(0,102,204,0.15)] px-6 py-2 rounded-xl transition-colors duration-200 flex items-center gap-2 font-medium"
          >
            确认发现 <span>→</span>
          </button>
        </div>
      </motion.div>
    </AnimatePresence>
  );
};
