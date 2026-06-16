import { useCallback, useEffect, useMemo, useState } from 'react';
import type {
  HomeIntentActionVM,
  HomeIntentExpandDataVM,
  HomeIntentKey,
  HomeIntentResultCardVM,
  HomeIntentSuggestionCardVM,
} from '@/types/homepage';

const HOME_INTENT_API = '/api/home/intent/expand';
const REQUEST_TIMEOUT_MS = 15000;

interface HomeIntentExpandEnvelope {
  code?: number;
  message?: string;
  data?: HomeIntentExpandResponse;
}

interface HomeIntentExpandResponse {
  intentType?: string;
  intentTitle?: string;
  replyText?: string;
  statusTags?: unknown[];
  resultCards?: unknown[];
  suggestionCards?: unknown[];
  actions?: unknown[];
}

type HomeIntentExpandState = 'idle' | 'loading' | 'ready' | 'empty' | 'error';

function normalizeTextArray(input: unknown) {
  if (!Array.isArray(input)) return [];

  return input
    .map((item) => (typeof item === 'string' ? item.trim() : ''))
    .filter(Boolean);
}

function adaptResultCards(input: unknown): HomeIntentResultCardVM[] {
  if (!Array.isArray(input)) return [];

  return input.reduce<HomeIntentResultCardVM[]>((list, item, index) => {
      const record = item as Record<string, unknown>;
      const title = typeof record.title === 'string' ? record.title.trim() : '';
      const desc = typeof record.desc === 'string' ? record.desc.trim() : '';

      if (!title || !desc) return list;

      list.push({
        id: typeof record.id === 'string' && record.id.trim() ? record.id.trim() : `result-${index}`,
        title,
        desc,
        tags: normalizeTextArray(record.tags),
        actionText: typeof record.actionText === 'string' ? record.actionText.trim() : undefined,
        actionUrl: typeof record.actionUrl === 'string' ? record.actionUrl.trim() : undefined,
      });

      return list;
    }, []);
}

function adaptSuggestionCards(input: unknown): HomeIntentSuggestionCardVM[] {
  if (!Array.isArray(input)) return [];

  return input.reduce<HomeIntentSuggestionCardVM[]>((list, item, index) => {
      const record = item as Record<string, unknown>;
      const title = typeof record.title === 'string' ? record.title.trim() : '';
      const desc = typeof record.desc === 'string' ? record.desc.trim() : '';

      if (!title || !desc) return list;

      list.push({
        id: typeof record.id === 'string' && record.id.trim() ? record.id.trim() : `suggestion-${index}`,
        title,
        desc,
        actionText: typeof record.actionText === 'string' ? record.actionText.trim() : undefined,
        actionUrl: typeof record.actionUrl === 'string' ? record.actionUrl.trim() : undefined,
      });

      return list;
    }, []);
}

function adaptActions(input: unknown): HomeIntentActionVM[] {
  if (!Array.isArray(input)) return [];

  return input.reduce<HomeIntentActionVM[]>((list, item) => {
      const record = item as Record<string, unknown>;
      const key = typeof record.key === 'string' ? record.key.trim() : '';
      const text = typeof record.text === 'string' ? record.text.trim() : '';

      if (!key || !text) return list;

      list.push({
        key,
        text,
        type:
          record.type === 'primary' || record.type === 'secondary' || record.type === 'ghost'
            ? record.type
            : undefined,
        url: typeof record.url === 'string' ? record.url.trim() : undefined,
      });

      return list;
    }, []);
}

function adaptIntentExpandData(intentType: HomeIntentKey, response: HomeIntentExpandResponse): HomeIntentExpandDataVM {
  const resultCards = adaptResultCards(response.resultCards);
  const suggestionCards = adaptSuggestionCards(response.suggestionCards);

  return {
    intentType,
    intentTitle: typeof response.intentTitle === 'string' ? response.intentTitle.trim() : '',
    replyText: typeof response.replyText === 'string' ? response.replyText.trim() : '',
    statusTags: normalizeTextArray(response.statusTags),
    resultCards,
    suggestionCards,
    actions: adaptActions(response.actions),
  };
}

function unwrapHomeIntentExpandResponse(payload: unknown) {
  const envelope = payload as HomeIntentExpandEnvelope;

  if (typeof envelope?.code === 'number') {
    if (envelope.code !== 0) {
      throw new Error(typeof envelope.message === 'string' && envelope.message.trim() ? envelope.message.trim() : '展开态接口返回异常');
    }

    return (envelope.data || {}) as HomeIntentExpandResponse;
  }

  return (payload || {}) as HomeIntentExpandResponse;
}

async function fetchHomeIntentExpand(intentType: HomeIntentKey, signal: AbortSignal) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  const abortCurrent = () => controller.abort();
  signal.addEventListener('abort', abortCurrent, { once: true });

  try {
    const response = await fetch(HOME_INTENT_API, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      cache: 'no-store',
      signal: controller.signal,
      body: JSON.stringify({ intentType }),
    });

    if (!response.ok) {
      throw new Error(`展开态接口返回 ${response.status}`);
    }

    const payload = await response.json();
    const data = unwrapHomeIntentExpandResponse(payload);
    return adaptIntentExpandData(intentType, data);
  } finally {
    signal.removeEventListener('abort', abortCurrent);
    window.clearTimeout(timeoutId);
  }
}

export function useHomeIntentExpand(activeIntentKey: HomeIntentKey | null) {
  const [data, setData] = useState<HomeIntentExpandDataVM | null>(null);
  const [state, setState] = useState<HomeIntentExpandState>('idle');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    if (!activeIntentKey) {
      setData(null);
      setState('idle');
      setErrorMessage(null);
      return;
    }

    const controller = new AbortController();

    setState('loading');
    setErrorMessage(null);

    fetchHomeIntentExpand(activeIntentKey, controller.signal)
      .then((nextData) => {
        setData(nextData);
        setState(nextData.resultCards.length === 0 && nextData.suggestionCards.length === 0 ? 'empty' : 'ready');
      })
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setData(null);
        setState('error');
        setErrorMessage(error instanceof Error ? error.message : '展开态整理失败，请稍后重试');
      });

    return () => controller.abort();
  }, [activeIntentKey, reloadToken]);

  const reload = useCallback(() => {
    if (!activeIntentKey) return;
    setReloadToken((value) => value + 1);
  }, [activeIntentKey]);

  return useMemo(
    () => ({
      data,
      state,
      errorMessage,
      reload,
    }),
    [data, state, errorMessage, reload],
  );
}
