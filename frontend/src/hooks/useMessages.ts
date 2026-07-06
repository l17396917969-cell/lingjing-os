import { useCallback, useEffect, useMemo, useState } from 'react';
import type { MessageVM } from '@/types/homepage';

const API_URL = '/api/v1/home/messages';
const POLL_INTERVAL_MS = 30000;

interface MessagesPayload {
  messages: MessageVM[];
  unread_count: number;
}

async function fetchMessages(signal: AbortSignal, role: string, limit: number): Promise<MessagesPayload> {
  const resp = await fetch(`${API_URL}?role=${encodeURIComponent(role)}&limit=${limit}`, {
    cache: 'no-store',
    signal,
  });
  if (!resp.ok) throw new Error(`messages ${resp.status}`);
  const payload = await resp.json() as { code: number; data: MessagesPayload | null };
  if (payload.code !== 0 || !payload.data) return { messages: [], unread_count: 0 };
  return {
    messages: Array.isArray(payload.data.messages) ? payload.data.messages : [],
    unread_count: typeof payload.data.unread_count === 'number' ? payload.data.unread_count : 0,
  };
}

export function useMessages(role: string = 'procurement', limit: number = 5) {
  const [messages, setMessages] = useState<MessageVM[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchMessages(controller.signal, role, limit)
      .then((d) => {
        setMessages(d.messages);
        setUnreadCount(d.unread_count);
      })
      .catch((e) => { console.warn('[messages] 加载失败:', e); });
    return () => controller.abort();
  }, [reloadToken, role, limit]);

  useEffect(() => {
    const id = window.setInterval(() => setReloadToken((v) => v + 1), POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, []);

  const reload = useCallback(() => setReloadToken((v) => v + 1), []);

  // markRead: 乐观更新 + 后端通知
  const markRead = useCallback(async (id: string) => {
    // 乐观更新
    setMessages((prev) =>
      prev.map((m) => (m.id === id ? { ...m, read: true } : m)),
    );
    setUnreadCount((prev) => Math.max(0, prev - 1));
    // 后端通知
    try {
      await fetch('/api/v1/home/messages/mark-read', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message_id: id }),
      });
    } catch (e) {
      console.warn('[messages] markRead 后端通知失败:', e);
    }
  }, []);

  return useMemo(
    () => ({ messages, unreadCount, markRead, reload }),
    [messages, unreadCount, markRead, reload],
  );
}
