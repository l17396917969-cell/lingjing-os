import { motion } from 'framer-motion';
import { FactoryApp } from '@/types';

interface EventListProps {
  apps: FactoryApp[];
  selectedAppId: string | null;
  appNodeCounts: Record<string, number>;
  onSelectApp: (app: FactoryApp) => void;
  onClear: () => void;
}

export default function EventList({ apps, selectedAppId, appNodeCounts, onSelectApp, onClear }: EventListProps) {
  return (
    <div className="glass-panel p-4 h-full flex flex-col">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-slate-800">事件应用</h2>
        {selectedAppId && (
          <button
            onClick={onClear}
            className="text-xs px-2 py-1 rounded bg-[rgba(0,102,204,0.08)] hover:bg-[rgba(0,102,204,0.12)] text-slate-600 transition-colors"
          >
            清除
          </button>
        )}
      </div>
      
      <div className="flex-1 overflow-y-auto space-y-2 pr-2 custom-scrollbar">
        {apps.map((app) => {
          const isSelected = selectedAppId === app.id;
          
          return (
            <motion.div
              key={app.id}
              whileHover={{ x: 4 }}
              onClick={() => onSelectApp(app)}
              className={`cursor-pointer rounded-lg p-3 transition-all duration-200 ${
                isSelected 
                  ? 'border-l-2 border-[#0066CC] bg-[rgba(0,102,204,0.05)] pl-3 shadow-[inset_0_0_20px_rgba(0,102,204,0.08)]' 
                  : 'pl-4 border-l-2 border-transparent hover:bg-[rgba(0,102,204,0.05)]'
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-lg font-medium text-slate-800">{app.name}</h3>
                <span className="text-sm text-slate-500">{appNodeCounts[app.id] ?? app.ontologyNodes.length} 个本体节点</span>
              </div>
              
              <div className="inline-flex gap-1 flex-wrap mt-1">
                {app.ontologyNodes.map((nodeId) => (
                  <span 
                    key={nodeId} 
                    className="text-xs px-2 py-0.5 rounded-full bg-[rgba(28,102,196,0.05)] text-slate-500 border border-[rgba(28,102,196,0.1)]"
                  >
                    {nodeId}
                  </span>
                ))}
              </div>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
}
