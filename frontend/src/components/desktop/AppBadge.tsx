import { motion } from 'framer-motion';

interface AppBadgeProps {
  count: number;
  appId: string;
}

export default function AppBadge({ count, appId }: AppBadgeProps) {
  if (count <= 0) return null;

  return (
    <motion.div
      animate={{ scale: [1, 1.2, 1] }}
      transition={{ repeat: Infinity, duration: 2, ease: 'easeInOut' }}
      className="absolute -top-1 -right-1 text-white text-xs font-bold rounded-full min-w-[20px] h-5 flex items-center justify-center px-1 z-10"
      style={{ backgroundColor: '#DC2626', boxShadow: '0 0 10px rgba(220, 38, 38, 0.6)' }}
      data-testid={`app-badge-${appId}`}
    >
      {count}
    </motion.div>
  );
}
