import { createContext, useContext, useState, useCallback, useEffect, ReactNode } from 'react';
import { FactoryApp, EventInstance, EventInstanceField, SubwayNode } from '@/types';
import demoApps from '@/data/demo_apps.json';
import type { GraphViewId } from '@/components/graph/GraphToggle';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

interface AppContextType {
  apps: FactoryApp[];
  addApp: (app: FactoryApp) => void;
  events: EventInstance[];
  eventsLoading: boolean;
  eventsError: string | null;
  addEvents: (newEvents: EventInstance[]) => void;
  getEventsForApp: (appId: string) => EventInstance[];
  getEventById: (eventId: string) => EventInstance | undefined;
  graphViewId: GraphViewId;
  setGraphViewId: (id: GraphViewId) => void;
}

const AppContext = createContext<AppContextType | undefined>(undefined);

function apiEventToInstance(
  evt: Record<string, unknown>,
  appSubwayMap?: FactoryApp['subwayMap'],
): EventInstance {
  const fields: Record<string, EventInstanceField[]> = {};

  const id = (evt.id ?? evt.eventId ?? evt.event_id ?? '') as string;
  const appId = (evt.appId ?? evt.app_id ?? '') as string;
  const title = (evt.title ?? '') as string;
  const subtitle = (evt.subtitle ?? '') as string;
  const rawPriority = (evt.priority ?? evt.businessImpactLevel ?? 'medium') as string;
  const priority = (['high', 'medium', 'low'].includes(rawPriority)
    ? rawPriority
    : rawPriority === 'P1' ? 'high' : rawPriority === 'P2' ? 'medium' : 'low') as 'high' | 'medium' | 'low';
  const timestamp = (evt.timestamp ?? evt.createdAt ?? evt.created_at ?? '') as string;
  const sourceSystem = (evt.source_system ?? evt.sourceSystem ?? '') as string;
  const ontologyNode = (evt.ontology_node ?? evt.ontologyNode ?? '') as string;
  const data = (evt.data ?? {}) as Record<string, unknown>;

  if (sourceSystem === 'WMS' || sourceSystem === 'MES') {
    const group = ontologyNode?.replace('obj:', '') || sourceSystem;
    fields[group] = Object.entries(data)
      .filter(([, v]) => v !== null && v !== undefined)
      .map(([k, v]) => ({
        api_name: k,
        display_name: k,
        data_type: typeof v === 'number' ? 'DT_DOUBLE' : 'DT_STRING',
        value: v as string | number | boolean,
      }));
  }

  const nodes: SubwayNode[] = appSubwayMap?.nodes?.map((n, i) => ({
    ...n,
    status: i === 0 ? 'completed' as const : i === 1 ? 'in-progress' as const : 'pending' as const,
  })) || [];

  return {
    id,
    appId,
    title: title + (subtitle ? ` — ${subtitle}` : ''),
    timestamp,
    priority,
    fields,
    subwayMap: { nodes },
  };
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [apps, setApps] = useState<FactoryApp[]>(demoApps as FactoryApp[]);
  const [events, setEvents] = useState<EventInstance[]>([]);
  const [eventsLoading, setEventsLoading] = useState(true);
  const [eventsError, setEventsError] = useState<string | null>(null);
  const [graphViewId, setGraphViewId] = useState<GraphViewId>('classic');

  useEffect(() => {
    setEventsLoading(true);
    setEventsError(null);

    fetch(`${ONTOLOGY_API}/events`, { cache: 'no-store' })
      .then((r) => r.json())
      .then((data) => {
        const apiEvents = data.events || [];
        const apiApps = data.apps || {};

        const appMap = new Map(apps.map((a) => [a.id, a]));

        const appCounts: Record<string, number> = {};
        for (const evt of apiEvents) {
          appCounts[evt.appId] = (appCounts[evt.appId] || 0) + 1;
        }
        for (const [appId, info] of Object.entries(apiApps) as [string, { count?: number }][]) {
          if (info.count !== undefined) {
            appCounts[appId] = Math.max(appCounts[appId] || 0, info.count);
          }
        }

        setApps((prev) =>
          prev.map((app) => ({
            ...app,
            badge: appCounts[app.id] ?? 0,
          }))
        );

        const converted: EventInstance[] = apiEvents.map((evt: Record<string, unknown>) =>
          apiEventToInstance(
            evt,
            appMap.get(evt.appId as string ?? evt.app_id as string)?.subwayMap,
          )
        );
        setEvents(converted);
        setEventsLoading(false);
      })
      .catch(() => {
        setEventsError('应用事件状态同步失败，当前显示的是本地应用目录。');
        setEventsLoading(false);
      });
  }, []);

  const addApp = (app: FactoryApp) => {
    setApps((prev) => [...prev, app]);
  };

  const addEvents = useCallback((newEvents: EventInstance[]) => {
    setEvents((prev) => [...prev, ...newEvents]);
  }, []);

  const getEventsForApp = useCallback(
    (appId: string) => events.filter((e) => e.appId === appId),
    [events],
  );

  const getEventById = useCallback(
    (eventId: string) => events.find((e) => e.id === eventId),
    [events],
  );

  return (
    <AppContext.Provider
      value={{
        apps, addApp, events, eventsLoading, eventsError, addEvents,
        getEventsForApp, getEventById,
        graphViewId, setGraphViewId,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const context = useContext(AppContext);
  if (context === undefined) {
    throw new Error('useAppContext must be used within an AppProvider');
  }
  return context;
}
