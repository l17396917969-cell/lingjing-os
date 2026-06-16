import HomeAppCard from './HomeAppCard';
import type { HomeAppItem } from '@/types/homepage';

interface HomeAppCategoryGroupProps {
  apps: HomeAppItem[];
  emptyText?: string;
}

export default function HomeAppCategoryGroup({ apps, emptyText = '暂无应用' }: HomeAppCategoryGroupProps) {
  if (apps.length === 0) {
    return <div className="pj-home-empty pj-home-app-empty">{emptyText}</div>;
  }

  return (
    <div className="pj-home-app-grid">
      {apps.map((app) => (
        <HomeAppCard key={app.id} app={app} />
      ))}
    </div>
  );
}
