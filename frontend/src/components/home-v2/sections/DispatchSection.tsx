import { type CSSProperties, type FormEvent } from 'react';
import { ArrowRight, Sparkles } from 'lucide-react';
import { heroBanner } from '@/config/homepageAssets';

export interface DispatchSuggestionVM {
  id: string;
  label: string;
  query: string;
}

interface DispatchSectionProps {
  query: string;
  onQueryChange: (v: string) => void;
  onSubmit: () => void;
  isSubmitting: boolean;
  isSubmitDisabled: boolean;
  submitError?: string;
  onClearError: () => void;
  suggestions: DispatchSuggestionVM[];
  recentChain?: string;
}

const DEFAULT_SUGGESTIONS: DispatchSuggestionVM[] = [
  { id: 'default-1', label: '帮我看看今天还有哪些事需要处理', query: '帮我看看今天还有哪些事需要处理' },
  { id: 'default-2', label: '检查下午排程还有没有新的风险', query: '检查下午排程还有没有新的风险' },
  { id: 'default-3', label: '把今天所有待确认草稿列一下', query: '把今天所有待确认草稿列一下' },
];

export default function DispatchSection({
  query,
  onQueryChange,
  onSubmit,
  isSubmitting,
  isSubmitDisabled,
  submitError,
  onClearError,
  suggestions,
  recentChain,
}: DispatchSectionProps) {
  const handleSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    onSubmit();
  };

  const handleSuggestionClick = (q: string) => {
    onQueryChange(q);
    onClearError();
  };

  const visibleSuggestions = suggestions.length > 0 ? suggestions : DEFAULT_SUGGESTIONS;

  return (
    <section
      className="pj-home-v2-hero-card pj-home-v2-dispatch-section content-card"
      style={{ '--pj-home-v2-hero-banner': `url(${heroBanner})` } as CSSProperties}
    >
      <div className="pj-home-v2-hero-main pj-home-v2-dispatch-main">
        <div className="pj-home-v2-hero-title-row">
          <span className="pj-home-v2-hero-title-icon" aria-hidden="true">
            <Sparkles size={22} strokeWidth={2.2} />
          </span>
          <h2 className="pj-home-v2-dispatch-title">还有什么要我处理的</h2>
        </div>
        <p className="pj-home-v2-hero-subtitle">
          你交代，我来负责后续跟进
        </p>

        <form className="pj-home-v2-hero-form pj-home-v2-dispatch-form" onSubmit={handleSubmit} noValidate>
          <div className={`pj-home-v2-hero-input-shell${isSubmitting ? ' is-disabled' : ''}`}>
            <input
              type="text"
              className="pj-home-v2-hero-input input-enhanced"
              placeholder="告诉我还有什么要跟进的…"
              value={query}
              onChange={(e) => onQueryChange(e.target.value)}
              disabled={isSubmitting}
              autoComplete="off"
            />
            <button
              type="submit"
              className="pj-home-v2-hero-submit btn-primary"
              disabled={isSubmitDisabled || isSubmitting}
              aria-label="交代"
            >
              <ArrowRight size={18} strokeWidth={2.5} />
            </button>
          </div>

          {submitError ? (
            <p className="pj-home-v2-hero-error" role="alert">
              {submitError}
            </p>
          ) : null}
        </form>

        <div className="pj-home-v2-hero-caption-row pj-home-v2-dispatch-chips">
          {visibleSuggestions.map((s) => (
            <button
              key={s.id}
              type="button"
              className="pj-home-v2-structured-entry"
              onClick={() => handleSuggestionClick(s.query)}
            >
              <span>{s.label}</span>
            </button>
          ))}
          {recentChain ? (
            <button
              type="button"
              className="pj-home-v2-structured-entry pj-home-v2-dispatch-chain"
              onClick={() => handleSuggestionClick(`继续跟进：${recentChain}`)}
            >
              <span>继续跟进：{recentChain}</span>
            </button>
          ) : null}
        </div>
      </div>
    </section>
  );
}
