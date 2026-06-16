import { CSSProperties, FormEvent, useState } from 'react';
import { ArrowRight } from 'lucide-react';
import { heroBanner } from '@/config/homepageAssets';

interface HomeHeroAgentSectionProps {
  onSubmitQuery: (query: string) => void;
}


export default function HomeHeroAgentSection({ onSubmitQuery }: HomeHeroAgentSectionProps) {
  const [query, setQuery] = useState('');

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedQuery = query.trim();
    if (!trimmedQuery) {
      return;
    }

    onSubmitQuery(trimmedQuery);
  };

  return (

    <section
      className="content-card pj-home-hero"
      style={{ '--pj-home-hero-banner': `url(${heroBanner})` } as CSSProperties}
    >
      <div className="pj-home-hero-shell">
        <div className="pj-home-hero-main">
          <h1 className="pj-home-hero-title">先问AI，快速定位业务问题与处理入口</h1>
        </div>

        <form onSubmit={handleSubmit} className="pj-home-ask-form">
          <div className="pj-home-ask-input-shell">
            <input
              type="text"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="输入问题，智能体将查询真实的 WMS/MES 数据"
              className="input-enhanced pj-home-input"
            />
            <button type="submit" className="btn-primary btn-md pj-home-submit" aria-label="进入智能体">
              <ArrowRight size={16} />
            </button>
          </div>


        </form>
      </div>
    </section>
  );
}
