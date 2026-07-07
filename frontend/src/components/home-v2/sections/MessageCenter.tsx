import { useNavigate } from 'react-router-dom';
import { useMessages } from '@/hooks/useMessages';
import { useRole } from '@/context/RoleContext';
import type { MessageVM } from '@/types/homepage';

// type 内部标识符 → 中文标签（禁止暴露内部标识符在 UI 上）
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

export default function MessageCenter() {
  const navigate = useNavigate();
  const { role } = useRole();
  const { messages, unreadCount, markRead } = useMessages(role, 5);

  const displayMessages = messages.slice(0, 4);

  if (displayMessages.length === 0) {
    return null;
  }

  const handleClick = (msg: MessageVM) => {
    if (!msg.read) {
      markRead(msg.id);
    }
  };

  const formatTime = (ts: string) => {
    try {
      const d = new Date(ts);
      const now = new Date();
      const diffMs = now.getTime() - d.getTime();
      const diffMin = Math.floor(diffMs / 60000);
      if (diffMin < 1) return '刚刚';
      if (diffMin < 60) return `${diffMin}分钟前`;
      const diffHr = Math.floor(diffMin / 60);
      if (diffHr < 24) return `${diffHr}小时前`;
      return `${d.getMonth() + 1}/${d.getDate()}`;
    } catch {
      return ts;
    }
  };

  return (
    <section className="pj-hv3-msg-section" aria-label="消息中心">
      <div className="pj-hv3-msg-section-header">
        <span className="pj-hv3-section-title">消息中心</span>
        {unreadCount > 0 && (
          <span className="pj-hv3-msg-unread-badge">{unreadCount}</span>
        )}
      </div>
      <div className="pj-hv3-msg-list">
        {displayMessages.map((msg) => (
          <button
            key={msg.id}
            type="button"
            className={`pj-hv3-msg-row ${msg.read ? 'pj-hv3-msg-row--read' : 'pj-hv3-msg-row--unread'}`}
            onClick={() => handleClick(msg)}
          >
            <span className={`pj-hv3-msg-tag pj-hv3-msg-tag--${TYPE_TONE[msg.type] || 'blue'}`}>
              {TYPE_LABELS[msg.type] || '通知'}
            </span>
            <span className="pj-hv3-msg-row-title">{msg.title}</span>
            <span className="pj-hv3-msg-row-time">{formatTime(msg.timestamp)}</span>
          </button>
        ))}
      </div>
      <button
        type="button"
        className="pj-hv3-msg-view-all"
        onClick={() => navigate('/messages')}
      >
        查看全部消息{unreadCount > 0 ? `(${unreadCount})` : ''}
      </button>
    </section>
  );
}
