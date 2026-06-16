import { useNavigate } from 'react-router-dom';
import PageTransition from '@/components/layout/PageTransition';
import { TheMachineTerminal, DiscoverySessionResult } from '@/components/terminal/TheMachineTerminal';

export default function TerminalPage() {
  const navigate = useNavigate();

  return (
    <PageTransition>
      <TheMachineTerminal
        onConfirm={(session: DiscoverySessionResult) =>
          navigate('/define?source=ai-discovery', { state: { session } })
        }
        onDiscard={() => navigate('/library')}
      />
    </PageTransition>
  );
}
