interface Props {
  /** strong = 首页氛围层；soft = 内页弱化层 */
  intensity?: 'strong' | 'soft';
}

export default function AIGradientBackdrop({ intensity = 'strong' }: Props) {
  return (
    <div className={`pj-aibg pj-aibg--${intensity}`} aria-hidden="true">
      <div className="pj-aibg-blob pj-aibg-blob--a" />
      <div className="pj-aibg-blob pj-aibg-blob--b" />
      <div className="pj-aibg-blob pj-aibg-blob--c" />
      <div className="pj-aibg-noise" />
    </div>
  );
}
