import { motion } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import {
  PackageSearch, ShieldAlert, Truck, BadgeCheck, Wrench, Thermometer,
  Cpu, Warehouse, Building2, ShoppingCart, Boxes, Archive, Factory,
  Gauge, ClipboardList, GitBranch, Box, Package, Zap, HardDrive,
  Hammer, CheckCircle, Network, Shapes, LucideIcon
} from 'lucide-react';
import { FactoryApp } from '@/types';
import AppBadge from './AppBadge';

const ICON_MAP: Record<string, LucideIcon> = {
  'package-search': PackageSearch,
  'shield-alert': ShieldAlert,
  'truck': Truck,
  'badge-check': BadgeCheck,
  'wrench': Wrench,
  'thermometer': Thermometer,
  'cpu': Cpu,
  'warehouse': Warehouse,
  'building-2': Building2,
  'shopping-cart': ShoppingCart,
  'boxes': Boxes,
  'archive': Archive,
  'factory': Factory,
  'gauge': Gauge,
  'clipboard-list': ClipboardList,
  'git-branch': GitBranch,
  'box': Box,
  'package': Package,
  'zap': Zap,
  'hard-drive': HardDrive,
  'hammer': Hammer,
  'check-circle': CheckCircle,
  'network': Network,
  'shapes': Shapes,
};

const COLOR_MAP: Record<string, string> = {
  cyan:    'from-[#0066CC]/15 to-[#0066CC]/8 text-[#0066CC]',
  red:     'from-[#DC2626]/15 to-[#DC2626]/8 text-[#DC2626]',
  green:   'from-[#00A383]/15 to-[#00A383]/8 text-[#00A383]',
  purple:  'from-[#4338CA]/15 to-[#4338CA]/8 text-[#4338CA]',
  amber:   'from-[#D97706]/15 to-[#D97706]/8 text-[#D97706]',
  yellow:  'from-yellow-600/15 to-yellow-600/8 text-yellow-700',
  blue:    'from-[#2563EB]/15 to-[#2563EB]/8 text-[#2563EB]',
  orange:  'from-orange-600/15 to-orange-600/8 text-orange-600',
  indigo:  'from-indigo-600/15 to-indigo-600/8 text-indigo-600',
  teal:    'from-teal-600/15 to-teal-600/8 text-teal-600',
  rose:    'from-rose-600/15 to-rose-600/8 text-rose-600',
  emerald: 'from-emerald-600/15 to-emerald-600/8 text-emerald-600',
  sky:     'from-sky-600/15 to-sky-600/8 text-sky-600',
  violet:  'from-violet-600/15 to-violet-600/8 text-violet-600',
  pink:    'from-pink-600/15 to-pink-600/8 text-pink-600',
};

interface DisplayApp {
  id: string;
  name: string;
  icon: string;
  color: string;
}

interface AppIconGridProps {
  apps: FactoryApp[];
  extraApps?: DisplayApp[];
}

export default function AppIconGrid({ apps, extraApps = [] }: AppIconGridProps) {
  const navigate = useNavigate();

  const containerVariants = {
    hidden: { opacity: 0 },
    show: {
      opacity: 1,
      transition: { staggerChildren: 0.08 },
    },
  };

  const itemVariants = {
    hidden: { opacity: 0, y: 20 },
    show: { opacity: 1, y: 0 },
  };

  return (
    <motion.div
      variants={containerVariants}
      initial="hidden"
      animate="show"
      className="grid grid-cols-5 gap-8 place-items-center"
    >
      {apps.map((app) => {
        const IconComponent = ICON_MAP[app.icon] || PackageSearch;
        const colorClasses = COLOR_MAP[app.color] || COLOR_MAP.cyan;

        const handleClick = () => {
          if (app.externalUrl) {
            window.open(app.externalUrl, '_blank');
          } else {
            navigate(`/app/${app.id}`);
          }
        };

        return (
          <motion.div
            key={app.id}
            variants={itemVariants}
            whileHover={{ scale: 1.08 }}
            whileTap={{ scale: 0.95 }}
            className="flex flex-col items-center cursor-pointer relative"
            onClick={handleClick}
            data-testid="app-icon"
          >
            <div
              className={`w-20 h-20 rounded-2xl bg-gradient-to-br ${colorClasses} flex items-center justify-center relative shadow-lg border border-[rgba(28,102,196,0.1)] backdrop-blur-sm`}
              data-testid={`app-icon-${app.id}`}
            >
              <IconComponent size={36} className="drop-shadow-md" />
              {app.badge !== undefined && app.badge > 0 && (
                <AppBadge count={app.badge} appId={app.id} />
              )}
            </div>
            <span className="text-sm text-slate-600 mt-2 text-center font-medium tracking-wide drop-shadow-sm">
              {app.name}
            </span>
          </motion.div>
        );
      })}

      {extraApps.map((app) => {
        const IconComponent = ICON_MAP[app.icon] || PackageSearch;
        const colorClasses = COLOR_MAP[app.color] || COLOR_MAP.cyan;

        return (
          <motion.div
            key={app.id}
            variants={itemVariants}
            className="flex flex-col items-center relative"
            data-testid="app-icon"
          >
            <div
              className={`w-20 h-20 rounded-2xl bg-gradient-to-br ${colorClasses} flex items-center justify-center relative shadow-lg border border-[rgba(28,102,196,0.1)] backdrop-blur-sm`}
              data-testid={`app-icon-${app.id}`}
            >
              <IconComponent size={36} className="drop-shadow-md" />
            </div>
            <span className="text-sm text-slate-600 mt-2 text-center font-medium tracking-wide drop-shadow-sm">
              {app.name}
            </span>
          </motion.div>
        );
      })}
    </motion.div>
  );
}
