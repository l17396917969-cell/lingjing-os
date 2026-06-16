import { motion } from 'framer-motion';
import { Home, LayoutGrid, MessageSquare, Library, BotMessageSquare, Settings, Workflow, Users } from 'lucide-react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useState } from 'react';

const SYSTEM_ICONS = [
  { id: 'home', icon: Home, label: '桌面', path: '/' },
  { id: 'apps', icon: LayoutGrid, label: '应用中心', path: '/apps' },
  { id: 'messages', icon: MessageSquare, label: '消息中心', path: '/messages' },
  { id: 'library', icon: Library, label: '事件库', path: '/library' },
  { id: 'agent', icon: BotMessageSquare, label: '智能体查询', path: '/agent' },
  { id: 'hr', icon: Users, label: '数字员工', path: '/hr' },
  { id: 'settings', icon: Settings, label: '系统设置', path: '/settings' },
  { id: 'define', icon: Workflow, label: '事件定义', path: '/define' },
];

export default function GlassDock() {
  const navigate = useNavigate();
  const location = useLocation();
  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);

  const handleIconClick = (item: typeof SYSTEM_ICONS[0]) => {
    navigate(item.path);
  };

  return (
    <div className="fixed bottom-[14px] left-1/2 -translate-x-1/2 z-50">
      <div className="glass-dock flex items-center gap-1.5 px-3.5 py-2.5">
        {SYSTEM_ICONS.map((item, index) => {
          const Icon = item.icon;
          const isActive = location.pathname === item.path;
          const isTwinActive = item.id === 'agent' && location.pathname === '/agent';
          
          let scale = 1;
          let y = 0;
          if (hoveredIndex === index) {
            scale = 1.5;
            y = -12;
          } else if (hoveredIndex !== null && Math.abs(hoveredIndex - index) === 1) {
            scale = 1.2;
            y = -6;
          }

          return (
            <div key={item.id} className="relative group">
              <div className="absolute -top-10 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-900/90 text-white text-xs rounded opacity-0 group-hover:opacity-100 transition-opacity whitespace-nowrap pointer-events-none border border-[rgba(28,102,196,0.15)]">
                {item.label}
              </div>
              
              <motion.button
                onHoverStart={() => setHoveredIndex(index)}
                onHoverEnd={() => setHoveredIndex(null)}
                onClick={() => handleIconClick(item)}
                animate={{ scale, y }}
                transition={{ type: 'spring', stiffness: 300, damping: 20 }}
                className={`glass-dock__item relative flex items-center justify-center rounded-[14px] transition-colors ${
                  isActive || isTwinActive
                    ? 'glass-dock__item--active text-[#0B72D9]'
                    : 'glass-dock__item--inactive text-[#8EA0B9] hover:text-[#5F7FA8]'
                }`}
              >
                <Icon className="glass-dock__icon" />
                {isActive && (
                   <div className="absolute -bottom-0.5 left-1/2 -translate-x-1/2 h-1 w-1 rounded-full bg-[#0B72D9]" />
                 )}
                {isTwinActive && (
                   <div className="glass-dock__item-ring absolute inset-0 rounded-[14px] glow-ring" />
                 )}
              </motion.button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
