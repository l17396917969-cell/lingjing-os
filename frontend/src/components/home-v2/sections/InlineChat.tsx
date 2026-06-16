import { useState, useRef, useEffect } from 'react';
import { Send, X, Loader2, Bot, User } from 'lucide-react';
import Markdown from 'react-markdown';

interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

interface InlineChatProps {
  initialQuery: string;
  onClose: () => void;
}

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

export default function InlineChat({ initialQuery, onClose }: InlineChatProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputValue, setInputValue] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const sentRef = useRef(false);

  async function sendMessage(text: string) {
    const userMsg: ChatMessage = { role: 'user', content: text };
    const history = messages.map((m) => ({ role: m.role, content: m.content }));
    setMessages((prev) => [...prev, userMsg]);
    setIsLoading(true);

    try {
      const resp = await fetch(`${ONTOLOGY_API}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, history }),
      });

      if (!resp.ok) {
        const errText = await resp.text();
        setMessages((prev) => [...prev, { role: 'assistant', content: `请求失败 (${resp.status})：${errText.slice(0, 120)}` }]);
        return;
      }

      const data = await resp.json();
      setMessages((prev) => [...prev, { role: 'assistant', content: data.reply || '未获取到回复' }]);
    } catch (err) {
      setMessages((prev) => [...prev, { role: 'assistant', content: `网络错误：${String(err)}` }]);
    } finally {
      setIsLoading(false);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }

  useEffect(() => {
    if (sentRef.current || !initialQuery) return;
    sentRef.current = true;
    sendMessage(initialQuery);
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const text = inputValue.trim();
    if (!text || isLoading) return;
    setInputValue('');
    sendMessage(text);
  };

  return (
    <div className="pj-hv3-inline-chat">
      <div className="pj-hv3-inline-chat-header">
        <span className="pj-hv3-inline-chat-title">正在回答</span>
        <button type="button" className="pj-hv3-inline-chat-close" onClick={onClose} aria-label="关闭">
          <X size={15} />
        </button>
      </div>

      <div className="pj-hv3-inline-chat-messages">
        {messages.map((msg, i) => (
          <div key={i} className={`pj-hv3-chat-msg pj-hv3-chat-msg--${msg.role}`}>
            <span className="pj-hv3-chat-msg-avatar" aria-hidden="true">
              {msg.role === 'user' ? <User size={13} /> : <Bot size={13} />}
            </span>
            <div className="pj-hv3-chat-msg-body">
              {msg.role === 'assistant'
                ? <Markdown>{msg.content}</Markdown>
                : <p>{msg.content}</p>}
            </div>
          </div>
        ))}

        {isLoading && (
          <div className="pj-hv3-chat-msg pj-hv3-chat-msg--assistant">
            <span className="pj-hv3-chat-msg-avatar" aria-hidden="true"><Bot size={13} /></span>
            <div className="pj-hv3-chat-thinking">
              <Loader2 size={13} className="pj-hv3-chat-thinking-icon" />
              <span>正在查询数据并整理结果…</span>
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form className="pj-hv3-inline-chat-form" onSubmit={handleSubmit}>
        <input
          ref={inputRef}
          type="text"
          className="pj-hv3-inline-chat-input"
          placeholder="继续追问…"
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          disabled={isLoading}
        />
        <button
          type="submit"
          className="pj-hv3-inline-chat-send"
          disabled={isLoading || !inputValue.trim()}
          aria-label="发送"
        >
          <Send size={14} />
        </button>
      </form>
    </div>
  );
}
