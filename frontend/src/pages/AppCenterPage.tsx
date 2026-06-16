import HomeAppCenter from '@/components/home/HomeAppCenter';
import PageTransition from '@/components/layout/PageTransition';
import { buildHomeAppCategories } from '@/config/homeAppCenter';
import { useAppContext } from '@/context/AppContext';

export default function AppCenterPage() {
  const { apps, eventsLoading, eventsError } = useAppContext();
  const categories = buildHomeAppCategories(apps);

  return (
    <PageTransition>
      <div className="pj-home-page">
        <div className="pj-home-v2-stack">
          <HomeAppCenter categories={categories} eventsLoading={eventsLoading} eventsError={eventsError} />
        </div>
      </div>
    </PageTransition>
  );
}
