import { useCallback, useEffect, useMemo, useState } from 'react';
import type { MessageVM } from '@/types/homepage';

// 源 A 唯一真源：知会档（proposal status=notified）。源 B message_store 已退役。
const API_URL = '/orchestrator/notifications';
const POLL_INTERVAL_MS = 30000;

interface MessagesPayload {
  messages: MessageVM[];
  unread_count: number;
}

interface NotificationDTO {
  id: string;
  category?: string;
  title?: string;
  body?: string;
  scanned_at?: string;
  read?: boolean;
}

function toMessageVM(n: NotificationDTO): MessageVM {
  return {
    id: n.id,
    type: n.category ?? '',
    title: n.title ?? '知会',
    body: n.body ?? '',
    timestamp: n.scanned_at ?? '',
    source: '系统',
    read: Boolean(n.read),
  };
}

async function fetchMessages(signal: AbortSignal, role: string, limit: number): Promise<MessagesPayload> {
  const resp = await fetch(`${API_URL}?role=${encodeURIComponent(role)}`, {
    cache: 'no-store',
    signal,
  });
  if (!resp.ok) throw new Error(`notifications ${resp.status}`);
  const payload = await resp.json() as { notifications?: NotificationDTO[]; unread_count?: number };
  const notifications = Array.isArray(payload.notifications) ? payload.notifications : [];
  return {
    messages: notifications.slice(0, limit).map(toMessageVM),
    unread_count: typeof payload.unread_count === 'number' ? payload.unread_count : 0,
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
    // 服务端已读态持久化（源 A）
    try {
      await fetch('/orchestrator/notifications/mark-read', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id }),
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
