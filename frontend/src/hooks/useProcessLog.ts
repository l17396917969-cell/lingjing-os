import { useCallback, useState } from 'react';

export type LogEntryType = 'info' | 'success' | 'warning' | 'error' | 'agent';

export interface ProcessLogEntry {
  id: string;
  timestamp: string;
  type: LogEntryType;
  message: string;
  agentId?: string;
  detail?: string;
}

export type SseStatus =
  | 'idle'
  | 'connecting'
  | 'streaming'
  | 'done'
  | 'error'
  | 'unconfigured';

interface AppendPayload {
  type: LogEntryType;
  message: string;
  agentId?: string;
  detail?: string;
}

export interface UseProcessLogReturn {
  entries: ProcessLogEntry[];
  sseStatus: SseStatus;
  setSseStatus: (s: SseStatus) => void;
  appendEntry: (payload: AppendPayload) => void;
  clearLog: () => void;
}

let _seq = 0;

export function useProcessLog(): UseProcessLogReturn {
  const [entries, setEntries] = useState<ProcessLogEntry[]>([]);
  const [sseStatus, setSseStatus] = useState<SseStatus>('idle');

  const appendEntry = useCallback((payload: AppendPayload) => {
    const entry: ProcessLogEntry = {
      id: `log-${Date.now()}-${_seq++}`,
      timestamp: new Date().toISOString(),
      ...payload,
    };
    setEntries((prev) => [...prev, entry]);
  }, []);

  const clearLog = useCallback(() => {
    setEntries([]);
  }, []);

  return { entries, sseStatus, setSseStatus, appendEntry, clearLog };
}
