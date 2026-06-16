import { useEffect } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useAppContext } from '@/context/AppContext';
import PageTransition from '@/components/layout/PageTransition';
import { EventLoopHeader } from '@/components/event-loop/EventLoopHeader';
import { EventWorkbenchLayout } from '@/components/event-loop/EventWorkbenchLayout';
import { EventGraphPanel } from '@/components/event-loop/EventGraphPanel';
import { AiProcessPanel } from '@/components/event-loop/AiProcessPanel';
import { useEventDetail } from '@/hooks/useEventDetail';
import { useProcessLog } from '@/hooks/useProcessLog';
import { getActionsForApp } from '@/config/eventActions';

export default function EventLoopPage() {
  const { appId } = useParams<{ appId: string }>();
  const [searchParams] = useSearchParams();
  const { apps } = useAppContext();
  const app = apps.find((a) => a.id === appId);

  const eventId = searchParams.get('eventId');

  const { eventDetail, graphData, loading, graphLoading } = useEventDetail(eventId);
  const processLog = useProcessLog();

  // Determine SSE availability
  useEffect(() => {
    const hasLlm = Boolean(import.meta.env.VITE_ORCHESTRATOR_API);
    if (!hasLlm) {
      processLog.setSseStatus('unconfigured');
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const actions = getActionsForApp(appId ?? '');

  const subwayNodes =
    eventDetail?.subwayMap?.nodes ?? app?.subwayMap?.nodes ?? [];

  if (!app && !loading) {
    return (
      <PageTransition>
        <div className="pj-event-loop-page" style={{ alignItems: 'center', justifyContent: 'center' }}>
          <div className="glass-panel" style={{ padding: 32 }}>
            <p style={{ color: 'var(--theme-text-secondary)' }}>应用未找到</p>
          </div>
        </div>
      </PageTransition>
    );
  }

  return (
    <PageTransition>
      <div className="pj-event-loop-page">
        <EventLoopHeader
          app={app ?? null}
          eventDetail={eventDetail ?? null}
          loading={loading}
        />

        {eventDetail ? (
          <EventWorkbenchLayout
            graphPanel={
              <EventGraphPanel
                graphData={graphData}
                loading={graphLoading}
                seedNodeId={eventDetail.ontologyNode}
              />
            }
            aiPanel={
              <AiProcessPanel
                event={eventDetail}
                actions={actions}
                processLog={processLog}
                ontologyNode={eventDetail.ontologyNode}
              />
            }
            subwayNodes={subwayNodes}
          />
        ) : (
          <div className="pj-el-canvas" style={{ alignItems: 'center', justifyContent: 'center', display: 'flex' }}>
            {loading ? (
              <p style={{ color: 'var(--theme-text-secondary)', fontSize: 14 }}>
                加载事件中...
              </p>
            ) : (
              <p style={{ color: 'var(--theme-text-secondary)', fontSize: 14 }}>
                未指定事件，请从事件库选择后进入
              </p>
            )}
          </div>
        )}
      </div>
    </PageTransition>
  );
}
