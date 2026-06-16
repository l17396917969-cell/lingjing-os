import HomePageV2 from '@/components/home-v2/HomePageV2';
import PageTransition from '@/components/layout/PageTransition';

export default function DesktopPage() {
  return (
    <PageTransition>
      <div className="pj-home-page">
        <HomePageV2 />
      </div>
    </PageTransition>
  );
}
