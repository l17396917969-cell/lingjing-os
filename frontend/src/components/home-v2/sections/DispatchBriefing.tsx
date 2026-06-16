import { type FormEvent, type ReactNode } from 'react';
import { ArrowRight, Square } from 'lucide-react';

export interface DispatchSuggestionVM {
  id: string;
  label: string;
  query: string;
}

interface DispatchBriefingProps {
  briefingSentence: ReactNode;
  briefingSubtitle: string;
  query: string;
  onQueryChange: (v: string) => void;
  onSubmit: () => void;
  isSubmitting: boolean;
  isSubmitDisabled: boolean;
  submitError?: string;
  onClearError: () => void;
  suggestions: DispatchSuggestionVM[];
  placeholder?: string;
  /** AI 思考/working 态：箭头变停止按钮 */
  isProcessing?: boolean;
  onStop?: () => void;
}

export default function DispatchBriefing({
  briefingSentence,
  briefingSubtitle,
  query,
  onQueryChange,
  onSubmit,
  isSubmitting,
  isSubmitDisabled,
  submitError,
  onClearError,
  suggestions,
  placeholder = '告诉我还有什么要跟进的',
  isProcessing = false,
  onStop,
}: DispatchBriefingProps) {
  const handleSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (isProcessing) { onStop?.(); return; }
    if (isSubmitDisabled || isSubmitting) return;
    onSubmit();
  };

  const handleSuggestionClick = (q: string) => {
    onQueryChange(q);
    onClearError();
  };

  return (
    <div className="pj-hv3-briefing-zone">
      {briefingSentence != null && (
        <div className="pj-hv3-briefing-text">
          <h1 className="pj-hv3-briefing-headline">{briefingSentence}</h1>
          <p className="pj-hv3-briefing-subtitle">{briefingSubtitle}</p>
        </div>
      )}

      {/* Chips 在输入框上方，与输入框左对齐 */}
      {suggestions.length > 0 && (
        <div className="pj-hv3-dispatch-chips">
          {suggestions.map((s) => (
            <button
              key={s.id}
              type="button"
              className="pj-hv3-dispatch-chip"
              onClick={() => handleSuggestionClick(s.query)}
              disabled={isSubmitting || isProcessing}
            >
              {s.label}
            </button>
          ))}
        </div>
      )}

      <form className="pj-hv3-dispatch-form" onSubmit={handleSubmit} noValidate>
        <div className={`pj-hv3-dispatch-shell${isSubmitting ? ' is-disabled' : ''}${isProcessing ? ' is-processing' : ''}`}>
          <input
            type="text"
            className="pj-hv3-dispatch-input"
            placeholder={isProcessing ? 'AI 正在分析，可点击停止…' : placeholder}
            value={query}
            onChange={(e) => onQueryChange(e.target.value)}
            disabled={isSubmitting}
            autoComplete="off"
          />
          {isProcessing ? (
            <button
              type="button"
              className="pj-hv3-dispatch-stop"
              onClick={onStop}
              aria-label="停止"
            >
              <Square size={14} strokeWidth={2} fill="currentColor" />
            </button>
          ) : (
            <button
              type="submit"
              className="pj-hv3-dispatch-submit"
              disabled={isSubmitDisabled || isSubmitting}
              aria-label="提交"
            >
              <ArrowRight size={16} strokeWidth={2.5} />
            </button>
          )}
        </div>
        {submitError ? (
          <p className="pj-hv3-dispatch-error" role="alert">{submitError}</p>
        ) : null}
      </form>
    </div>
  );
}
