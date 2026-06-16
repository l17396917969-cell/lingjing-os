import { useEffect, useMemo, useState } from 'react';
import { Search } from 'lucide-react';
import HomeAppCategoryGroup from './HomeAppCategoryGroup';
import type { HomeAppCategory } from '@/types/homepage';

const ALL_TAB_ID = 'all';

interface HomeAppCenterProps {
  categories: HomeAppCategory[];
  eventsLoading?: boolean;
  eventsError?: string | null;
}

export default function HomeAppCenter({ categories, eventsLoading = false, eventsError = null }: HomeAppCenterProps) {
  const visibleCategories = useMemo(
    () => categories.filter((category) => category.apps.length > 0),
    [categories],
  );
  const totalApps = useMemo(
    () => visibleCategories.reduce((sum, category) => sum + category.apps.length, 0),
    [visibleCategories],
  );

  const [activeTabId, setActiveTabId] = useState(ALL_TAB_ID);
  const [searchKeyword, setSearchKeyword] = useState('');

  useEffect(() => {
    if (activeTabId !== ALL_TAB_ID && !visibleCategories.some((category) => category.id === activeTabId)) {
      setActiveTabId(ALL_TAB_ID);
    }
  }, [activeTabId, visibleCategories]);

  const normalizedKeyword = searchKeyword.trim().toLowerCase();

  const matchedCategories = useMemo(
    () =>
      visibleCategories.map((category) => ({
        ...category,
        apps: category.apps.filter((app) => {
          if (!normalizedKeyword) {
            return true;
          }

          return [app.name, app.description].some((field) => field.toLowerCase().includes(normalizedKeyword));
        }),
      })),
    [normalizedKeyword, visibleCategories],
  );

  const tabs = useMemo(
    () => [
      { id: ALL_TAB_ID, title: '全部应用' },
      ...visibleCategories.map((category) => ({ id: category.id, title: category.title })),
    ],
    [visibleCategories],
  );

  const displayApps = useMemo(() => {
    if (activeTabId === ALL_TAB_ID) {
      return matchedCategories.flatMap((category) => category.apps);
    }

    return matchedCategories.find((category) => category.id === activeTabId)?.apps ?? [];
  }, [activeTabId, matchedCategories]);

  return (
    <section className="content-card pj-home-app-center">
      <div className="card-header pj-home-app-header">
        <div>
          <h2 className="card-title">应用中心</h2>
        </div>

        <div className="pj-home-app-actions">
          <span className="badge badge-info">{displayApps.length} / {totalApps} 个应用</span>
          <label className="pj-home-app-search" aria-label="搜索应用">
            <Search size={14} className="pj-home-app-search-icon" aria-hidden="true" />
            <input
              type="text"
              value={searchKeyword}
              onChange={(event) => setSearchKeyword(event.target.value)}
              placeholder="搜索应用"
              className="search-input pj-home-app-search-input"
            />
          </label>
        </div>
      </div>

      {eventsLoading ? (
        <div className="pj-home-app-note pj-home-status-banner pj-home-status-banner--info">正在同步应用事件状态...</div>
      ) : null}

      {eventsError ? (
        <div className="pj-home-app-note pj-home-status-banner pj-home-status-banner--warning">{eventsError}</div>
      ) : null}

      <div className="pj-home-app-controls">
        <div className="nav-tabs pj-home-app-tabs" role="tablist" aria-label="应用中心分类切换">
          {tabs.map((tab) => {
            const active = tab.id === activeTabId;

            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setActiveTabId(tab.id)}
                className={`nav-tab${active ? ' active' : ''}`}
              >
                {tab.title}
              </button>
            );
          })}
        </div>
      </div>

      <HomeAppCategoryGroup
        apps={displayApps}
        emptyText={searchKeyword ? '当前筛选条件下暂无匹配应用' : '当前分类下暂无应用'}
      />
    </section>
  );
}
