import { useNavigate } from 'react-router-dom';
import {
  Archive,
  BadgeCheck,
  Box,
  Boxes,
  Building2,
  CheckCircle,
  ClipboardList,
  Cpu,
  Factory,
  Gauge,
  GitBranch,
  Hammer,
  HardDrive,
  LucideIcon,
  Network,
  Package,
  PackageSearch,
  Shapes,
  ShieldAlert,
  ShoppingCart,
  Thermometer,
  Truck,
  Warehouse,
  Wrench,
  Zap,
} from 'lucide-react';
import AppBadge from '@/components/desktop/AppBadge';
import { getHomepageAppIcon, getHomepageAppTone } from '@/config/homepageAssets';
import type { HomeAppItem } from '@/types/homepage';

const ICON_MAP: Record<string, LucideIcon> = {
  'package-search': PackageSearch,
  'shield-alert': ShieldAlert,
  truck: Truck,
  'badge-check': BadgeCheck,
  wrench: Wrench,
  thermometer: Thermometer,
  cpu: Cpu,
  warehouse: Warehouse,
  'building-2': Building2,
  'shopping-cart': ShoppingCart,
  boxes: Boxes,
  archive: Archive,
  factory: Factory,
  gauge: Gauge,
  'clipboard-list': ClipboardList,
  'git-branch': GitBranch,
  box: Box,
  package: Package,
  zap: Zap,
  'hard-drive': HardDrive,
  hammer: Hammer,
  'check-circle': CheckCircle,
  network: Network,
  shapes: Shapes,
};

interface HomeAppCardProps {
  app: HomeAppItem;
}

export default function HomeAppCard({ app }: HomeAppCardProps) {
  const navigate = useNavigate();
  const IconComponent = ICON_MAP[app.icon] || PackageSearch;
  const iconImage = getHomepageAppIcon(app);
  const clickable = !app.disabled && (app.route || app.externalUrl);
  const toneClassName = `pj-home-app-entry--tone-${getHomepageAppTone(app)}`;

  const handleClick = () => {
    if (!clickable) {
      return;
    }

    if (app.externalUrl) {
      window.open(app.externalUrl, '_blank');
      return;
    }

    if (app.route) {
      navigate(app.route);
    }
  };

  const content = (
    <>
      <div className="pj-home-app-entry-icon-wrap">
        <div className={`pj-home-app-entry-icon ${toneClassName}`}>
          {iconImage ? (
            <img src={iconImage} alt="" className="pj-home-app-entry-icon-image" loading="lazy" />
          ) : (
            <IconComponent size={24} />
          )}
          {app.badge !== undefined && app.badge > 0 && <AppBadge count={app.badge} appId={app.id} />}
        </div>
      </div>

      <div className="pj-home-app-entry-body">
        <div className="pj-home-app-entry-meta">
          <p className="pj-home-app-entry-title">{app.name}</p>
        </div>
        <p className="pj-home-app-entry-desc">{app.description}</p>
      </div>
    </>
  );

  if (clickable) {
    return (
      <button
        type="button"
        onClick={handleClick}
        className={`pj-home-app-entry pj-home-app-entry--clickable ${toneClassName}`}
      >
        {content}
      </button>
    );
  }

  return <div className={`pj-home-app-entry pj-home-app-entry--static ${toneClassName}`}>{content}</div>;
}
