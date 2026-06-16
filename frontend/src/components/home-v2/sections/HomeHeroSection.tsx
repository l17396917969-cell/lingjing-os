import { type CSSProperties, type FormEvent, type ReactNode } from 'react';
import { ArrowRight, Sparkles } from 'lucide-react';
import { heroBanner } from '@/config/homepageAssets';

interface StructuredEntry {
  key: string;
  label: string;
  onClick: () => void;
}

interface HomeHeroSectionProps {
  query: string;
  onQueryChange: (value: string) => void;
  onSubmit: () => void | Promise<unknown>;
  isSubmitting: boolean;
  isSubmitDisabled?: boolean;
  submitError: string | null;
  onClearError: () => void;
  helperText: string;
  structuredEntries: StructuredEntry[];
  activeEntryKey: string | null;
  expandedContent?: ReactNode;
  expanded?: boolean;
  statusLine?: string;
}

export default function HomeHeroSection({
  query,
  onQueryChange,
  onSubmit,
  isSubmitting,
  isSubmitDisabled = false,
  submitError,
  onClearError,
  helperText,
  structuredEntries,
  activeEntryKey,
  expandedContent,
  expanded = false,
  statusLine,
}: HomeHeroSectionProps) {
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void onSubmit();
  };

  return (
    <section
      className={`pj-home-v2-hero-card content-card${expanded ? ' is-expanded' : ''}`}
      style={{ '--pj-home-v2-hero-banner': `url(${heroBanner})` } as CSSProperties}
    >
      <div className="pj-home-v2-hero-main">
        <div className="pj-home-v2-hero-copy">
          <div className="pj-home-v2-hero-title-row">
            <span className="pj-home-v2-hero-title-icon" aria-hidden="true">
              <Sparkles size={24} strokeWidth={2.2} />
            </span>
            <h1 className="pj-home-v2-hero-title">
              {statusLine || 'AI为您全局调度，先问系统，再行动'}
            </h1>
          </div>
        </div>

        <form className="pj-home-v2-hero-form" onSubmit={handleSubmit}>
          <div className="pj-home-v2-hero-input-shell">
            <input
              type="text"
              className="pj-home-v2-hero-input input-enhanced"
              value={query}
              onChange={(event) => {
                if (submitError) onClearError();
                onQueryChange(event.target.value);
              }}
              placeholder="说说你现在想先处理什么..."
              aria-label="智能协同入口"
            />
            <button
              type="submit"
              className="pj-home-v2-hero-submit btn-primary btn-md"
              disabled={isSubmitting || isSubmitDisabled}
              aria-label="提交首页智能查询"
            >
              <ArrowRight size={16} />
            </button>
          </div>
          <div className="pj-home-v2-hero-caption-row">
            <p className="pj-home-v2-hero-caption">{helperText}</p>
            {submitError ? <span className="pj-home-v2-hero-error">{submitError}</span> : null}
          </div>
          <div className="pj-home-v2-structured-list" role="list" aria-label="结构化入口">
            {structuredEntries.map((entry) => (
              <button
                key={entry.key}
                type="button"
                className={`pj-home-v2-structured-entry${activeEntryKey === entry.key ? ' is-active' : ''}`}
                onClick={entry.onClick}
              >
                <span>{entry.label}</span>
              </button>
            ))}
          </div>
        </form>
        {expandedContent ? <div className="pj-home-v2-expand-body">{expandedContent}</div> : null}
      </div>
    </section>
  );
}
