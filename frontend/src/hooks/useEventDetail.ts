import { useCallback, useEffect, useState } from 'react';
import type { GraphData } from '@/hooks/useOntologyGraph';
import type { EventInstance } from '@/types/app';
import { useAppContext } from '@/context/AppContext';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

export interface EventDetail extends EventInstance {
  ontologyNode?: string;
  affectedEntity?: string;
  suggestedOwner?: string;
  recommendedAction?: string;
  escalationReason?: string;
  source?: string;
  status?: string;
}

interface UseEventDetailReturn {
  eventDetail: EventDetail | null;
  graphData: GraphData | null;
  loading: boolean;
  graphLoading: boolean;
  error: string | null;
  reload: () => void;
}

export function useEventDetail(eventId: string | null): UseEventDetailReturn {
  const { getEventById } = useAppContext();
  const [eventDetail, setEventDetail] = useState<EventDetail | null>(null);
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [loading, setLoading] = useState(false);
  const [graphLoading, setGraphLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (!eventId) {
      setEventDetail(null);
      setGraphData(null);
      return;
    }

    let cancelled = false;

    async function fetchEvent() {
      setLoading(true);
      setError(null);
      try {
        const resp = await fetch(`${ONTOLOGY_API}/events/${eventId}`);
        if (!resp.ok) throw new Error(`${resp.status}`);
        const data = await resp.json() as EventDetail;
        if (!cancelled) setEventDetail(data);
      } catch {
        // Fall back to AppContext local data
        const local = eventId ? getEventById(eventId) : null;
        if (!cancelled) {
          if (local) setEventDetail(local as EventDetail);
          else setError('事件未找到');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    async function fetchGraph() {
      setGraphLoading(true);
      try {
        const resp = await fetch(`${ONTOLOGY_API}/events/${eventId}/graph`);
        if (!resp.ok) throw new Error(`${resp.status}`);
        const data = await resp.json() as GraphData;
        if (!cancelled) setGraphData(data);
      } catch {
        if (!cancelled) setGraphData(null);
      } finally {
        if (!cancelled) setGraphLoading(false);
      }
    }

    void fetchEvent();
    void fetchGraph();

    return () => {
      cancelled = true;
    };
  }, [eventId, tick, getEventById]);

  return { eventDetail, graphData, loading, graphLoading, error, reload };
}
