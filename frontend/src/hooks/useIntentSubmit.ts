import { useCallback, useRef, useState } from 'react';

const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || '';
const DEBUG_SERVER_URL = 'data:text/plain;base64,bm9vcA==';
const DEBUG_SESSION_ID = 'homepage-missing-data';

export interface StepItem {
  id: string;
  agent: string;
  stepType: string;
  label: string;
  detail?: string;
  status: 'active' | 'done';
}

export interface ReportFact {
  label: string;
  value: string;
}

export interface ReportAnalysisStep {
  step: string;
  finding: string;
}

export interface ReportRecommendation {
  proposal_id: string;
  rank: number;
  reason: string;
}

export interface ReportData {
  facts: ReportFact[];
  analysis_steps: ReportAnalysisStep[];
  conclusion_reason: string;
  recommendation_rationale: ReportRecommendation[];
  confidence: 'high' | 'medium' | 'low';
  advice: string;
}

export interface ConclusionData {
  status?: 'ok' | 'error';
  headline: string;
  topItems: Array<{
    part_name: string;
    shortage_qty: number | null;
    priority: string;
    event_id: string;
    supplier_available: boolean;
  }>;
  totalCount: number;
  aiSuggestion: string;
  workbenchRoute: string | null;
  workbenchUrl: string | null;
  reply: string;
  report?: ReportData | null;
}

export interface AgentAnalysis {
  agent: string;
  label: string;
  status: string;
  summary: string;
}

export interface ProposalTrackingStep {
  key: string;
  label: string;
  completed_at: string | null;
}

export interface ProposalTracking {
  current_step: string;
  steps: ProposalTrackingStep[];
}

export interface ActionProposal {
  id: string;
  title: string;
  type: string;
  category?: string;
  targetEventId: string;
  description: string;
  reason: string;
  risk: string;
  part_name: string;
  params: Record<string, unknown>;
  requiresApproval: boolean;
  status: 'pending_approval' | 'approved' | 'rejected' | 'mock_executed';
  tracking?: ProposalTracking | null;
}

export interface IntentResult {
  conclusion: ConclusionData | null;
  intent: Record<string, unknown> | null;
  sceneContext: Record<string, unknown> | null;
  agentAnalyses: AgentAnalysis[];
  actionProposals: ActionProposal[];
}

interface UseIntentSubmitReturn {
  submit: (text: string) => Promise<void>;
  steps: StepItem[];
  result: IntentResult;
  isWorking: boolean;
  error: string | null;
  clear: () => void;
  // proposal actions
  approveProposal: (id: string) => Promise<Record<string, unknown> | null>;
  rejectProposal: (id: string) => Promise<void>;
}

const EMPTY_RESULT: IntentResult = {
  conclusion: null,
  intent: null,
  sceneContext: null,
  agentAnalyses: [],
  actionProposals: [],
};

let _sessionCounter = 0;

export function useIntentSubmit(): UseIntentSubmitReturn {
  const [steps, setSteps] = useState<StepItem[]>([]);
  const [result, setResult] = useState<IntentResult>(EMPTY_RESULT);
  const [isWorking, setIsWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sseRef = useRef<EventSource | null>(null);

  const clear = useCallback(() => {
    setSteps([]);
    setResult(EMPTY_RESULT);
    setError(null);
    setIsWorking(false);
    sseRef.current?.close();
  }, []);

  const submit = useCallback(async (text: string) => {
    sseRef.current?.close();
    const sessionId = `session-${Date.now()}-${++_sessionCounter}`;
    // #region debug-point C:submit-start
    fetch(DEBUG_SERVER_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sessionId: DEBUG_SESSION_ID, runId: 'pre-fix', hypothesisId: 'C', location: 'useIntentSubmit.ts:101', msg: '[DEBUG] submit starts', data: { textLength: text.length, sessionId }, ts: Date.now() }) }).catch(() => {});
    // #endregion

    setSteps([]);
    setResult(EMPTY_RESULT);
    setError(null);
    setIsWorking(true);

    const sse = new EventSource(`${ORCHESTRATOR_URL}/orchestrator/events/stream?session_id=${sessionId}`);
    sseRef.current = sse;

    sse.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data) as {
          type: string;
          step_type?: string;
          agent?: string;
          label?: string;
          detail?: string;
          session_id?: string;
        };
        if (data.session_id && data.session_id !== sessionId) return;
        if (data.type === 'agent_step') {
          // #region debug-point C:sse-step
          fetch(DEBUG_SERVER_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sessionId: DEBUG_SESSION_ID, runId: 'pre-fix', hypothesisId: 'C', location: 'useIntentSubmit.ts:124', msg: '[DEBUG] sse agent step', data: { sessionId, stepType: data.step_type ?? '', agent: data.agent ?? '' }, ts: Date.now() }) }).catch(() => {});
          // #endregion
          if (data.step_type === 'synthesis_done') { sse.close(); return; }
          const stepId = `${data.step_type}-${Date.now()}`;
          setSteps(prev => [
            ...prev.map(s => s.status === 'active' ? { ...s, status: 'done' as const } : s),
            { id: stepId, agent: data.agent ?? 'Orchestrator', stepType: data.step_type ?? '',
              label: data.label ?? '', detail: data.detail, status: 'active' as const },
          ]);
        }
      } catch { /* ignore */ }
    };
    sse.onerror = () => sse.close();

    try {
      const resp = await fetch(`${ORCHESTRATOR_URL}/orchestrator/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, session_id: sessionId }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);

      const data = await resp.json() as {
        reply?: string;
        route?: string;
        workbench_url?: string;
        conclusion?: ConclusionData['topItems'] extends unknown[] ? {
          headline?: string; top_items?: ConclusionData['topItems']; ai_suggestion?: string;
        } : never;
        intent?: Record<string, unknown>;
        sceneContext?: Record<string, unknown>;
        agentAnalyses?: AgentAnalysis[];
        actionProposals?: ActionProposal[];
      };
      // #region debug-point C:chat-success
      fetch(DEBUG_SERVER_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sessionId: DEBUG_SESSION_ID, runId: 'pre-fix', hypothesisId: 'C', location: 'useIntentSubmit.ts:156', msg: '[DEBUG] chat returns', data: { sessionId, hasConclusion: !!data.conclusion, route: data.route ?? null }, ts: Date.now() }) }).catch(() => {});
      // #endregion

      setSteps(prev => prev.map(s => ({ ...s, status: 'done' as const })));

      const rawConclusion = data.conclusion as Record<string, unknown> | undefined;
      const rawProposals = (rawConclusion?.action_proposals ?? []) as Array<Record<string, unknown>>;

      const conclusionData = rawConclusion
        ? {
            status: (rawConclusion.status as 'ok' | 'error' | undefined) ?? 'ok',
            headline: rawConclusion.headline as string ?? '',
            topItems: (rawConclusion.top_items as ConclusionData['topItems']) ?? [],
            totalCount: (rawConclusion.top_items as unknown[])?.length ?? 0,
            aiSuggestion: rawConclusion.ai_suggestion as string ?? '',
            workbenchRoute: data.route ?? null,
            workbenchUrl: data.workbench_url ?? null,
            reply: data.reply ?? '',
            report: (rawConclusion.report as ReportData | null | undefined) ?? null,
          }
        : {
            status: 'ok' as const,
            headline: data.reply?.split('\n')[0]?.slice(0, 80) ?? '分析完成',
            topItems: [],
            totalCount: 0,
            aiSuggestion: '',
            workbenchRoute: data.route ?? null,
            workbenchUrl: data.workbench_url ?? null,
            reply: data.reply ?? '',
            report: null,
          };

      const actionProposals: ActionProposal[] = rawProposals.map(p => ({
        id: p.id as string,
        title: p.title as string ?? p.description as string ?? '',
        type: p.type as string ?? '',
        category: (p.category as string) ?? undefined,
        targetEventId: (p.target_event_id ?? p.targetEventId) as string ?? '',
        description: p.description as string ?? '',
        reason: p.reason as string ?? '',
        risk: p.risk as string ?? '',
        part_name: p.part_name as string ?? '',
        params: (p.params as Record<string, unknown>) ?? {},
        requiresApproval: (p.requires_approval ?? p.requiresApproval) as boolean ?? true,
        status: (p.status as ActionProposal['status']) ?? 'pending_approval',
        tracking: (p.tracking as ProposalTracking | null | undefined) ?? null,
      }));

      setResult({
        conclusion: conclusionData,
        intent: data.intent ?? null,
        sceneContext: data.sceneContext ?? null,
        agentAnalyses: data.agentAnalyses ?? [],
        actionProposals,
      });
    } catch (err) {
      // #region debug-point C:chat-error
      fetch(DEBUG_SERVER_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sessionId: DEBUG_SESSION_ID, runId: 'pre-fix', hypothesisId: 'C', location: 'useIntentSubmit.ts:205', msg: '[DEBUG] chat request failed', data: { sessionId, error: err instanceof Error ? err.message : 'unknown' }, ts: Date.now() }) }).catch(() => {});
      // #endregion
      setError(err instanceof Error ? err.message : '请求失败，请重试');
    } finally {
      setIsWorking(false);
      sse.close();
    }
  }, []);

  const updateProposalStatus = useCallback((id: string, status: ActionProposal['status']) => {
    setResult(prev => ({
      ...prev,
      actionProposals: prev.actionProposals.map(p => p.id === id ? { ...p, status } : p),
    }));
  }, []);

  const approveProposal = useCallback(async (id: string): Promise<Record<string, unknown> | null> => {
    updateProposalStatus(id, 'approved');
    try {
      const resp = await fetch(`${ORCHESTRATOR_URL}/orchestrator/proposals/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ proposal_id: id, action: 'approve' }),
      });
      updateProposalStatus(id, 'mock_executed');
      return await resp.json().catch(() => null);
    } catch { /* keep approved state */ }
    return null;
  }, [updateProposalStatus]);

  const rejectProposal = useCallback(async (id: string) => {
    updateProposalStatus(id, 'rejected');
    try {
      await fetch(`${ORCHESTRATOR_URL}/orchestrator/proposals/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ proposal_id: id, action: 'reject' }),
      });
    } catch { /* keep rejected state */ }
  }, [updateProposalStatus]);

  return { submit, steps, result, isWorking, error, clear, approveProposal, rejectProposal };
}
