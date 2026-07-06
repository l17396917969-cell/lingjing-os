import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell } from 'lucide-react';
import { useMessages } from '@/hooks/useMessages';
import { useRole } from '@/context/RoleContext';
import type { MessageVM } from '@/types/homepage';

// type 内部标识符 → 中文标签（与首页消息中心保持一致，禁止暴露内部标识符）
const TYPE_LABELS: Record<string, string> = {
  shipment_update: '到货更新',
  approval_result: '审批结果',
  calibration_complete: '校准完成',
  stock_alert: '库存预警',
  engine_complete: '处置完成',
};
const TYPE_TONE: Record<string, string> = {
  shipment_update: 'blue',
  approval_result: 'green',
  calibration_complete: 'purple',
  stock_alert: 'red',
  engine_complete: 'green',
};

function formatTime(ts: string): string {
  try {
    const d = new Date(ts);
    const diffMin = Math.floor((Date.now() - d.getTime()) / 60000);
    if (diffMin < 1) return '刚刚';
    if (diffMin < 60) return `${diffMin}分钟前`;
    const diffHr = Math.floor(diffMin / 60);
    if (diffHr < 24) return `${diffHr}小时前`;
    return `${d.getMonth() + 1}/${d.getDate()}`;
  } catch {
    return ts;
  }
}

export default function MessageBell() {
  const navigate = useNavigate();
  const { role } = useRole();
  const { messages, unreadCount, markRead } = useMessages(role, 5);
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, [open]);

  const preview = messages.slice(0, 4);

  const handleRowClick = (msg: MessageVM) => {
    if (!msg.read) markRead(msg.id);
  };

  return (
    <div className="pj-msgbell" ref={rootRef}>
      <button
        type="button"
        className="pj-msgbell-btn"
        aria-label={unreadCount > 0 ? `消息通知，${unreadCount} 条未读` : '消息通知'}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <Bell size={18} />
        {unreadCount > 0 && (
          <span className="pj-msgbell-badge">{unreadCount > 99 ? '99+' : unreadCount}</span>
        )}
      </button>

      {open && (
        <div className="pj-msgbell-dropdown" role="menu">
          <div className="pj-msgbell-dd-head">
            <span className="pj-msgbell-dd-title">消息中心</span>
            {unreadCount > 0 && (
              <span className="pj-msgbell-dd-unread">{unreadCount} 条未读</span>
            )}
          </div>

          {preview.length === 0 ? (
            <div className="pj-msgbell-empty">暂无消息</div>
          ) : (
            <div className="pj-msgbell-list">
              {preview.map((msg) => (
                <button
                  key={msg.id}
                  type="button"
                  className={`pj-msgbell-row ${msg.read ? 'is-read' : ''}`}
                  onClick={() => handleRowClick(msg)}
                >
                  <span className={`pj-msgbell-tag pj-msgbell-tag--${TYPE_TONE[msg.type] || 'blue'}`}>
                    {TYPE_LABELS[msg.type] || '通知'}
                  </span>
                  <span className="pj-msgbell-row-title">{msg.title}</span>
                  <span className="pj-msgbell-row-time">{formatTime(msg.timestamp)}</span>
                </button>
              ))}
            </div>
          )}

          <button
            type="button"
            className="pj-msgbell-viewall"
            onClick={() => {
              setOpen(false);
              navigate('/messages');
            }}
          >
            查看全部消息{unreadCount > 0 ? `(${unreadCount})` : ''}
          </button>
        </div>
      )}
    </div>
  );
}
