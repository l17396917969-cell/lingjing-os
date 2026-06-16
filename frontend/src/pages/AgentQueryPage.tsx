import { useNavigate, useSearchParams } from 'react-router-dom';
import PageTransition from '@/components/layout/PageTransition';
import { TheMachineTerminal, DiscoverySessionResult } from '@/components/terminal/TheMachineTerminal';

export default function AgentQueryPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialQuery = searchParams.get('q')?.trim() || '';

  return (
    <PageTransition>
      <div className="pj-agent-page">
        <TheMachineTerminal
          initialQuery={initialQuery}
          onConfirm={(session: DiscoverySessionResult) =>
            navigate('/define?source=ai-discovery', { state: { session } })
          }
          onDiscard={() => navigate('/library')}
        />
      </div>
    </PageTransition>
  );
}
