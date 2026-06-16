import { Sun, Moon, Monitor } from 'lucide-react';
import { useTheme, type ThemeMode } from '@/hooks/useTheme';

const NEXT_MODE: Record<ThemeMode, ThemeMode> = {
  light: 'dark',
  dark:  'auto',
  auto:  'light',
};

const LABEL: Record<ThemeMode, string> = {
  light: '浅色',
  dark:  '深色',
  auto:  '跟随系统',
};

export default function ThemeToggle() {
  const { mode, setMode } = useTheme();
  const Icon = mode === 'light' ? Sun : mode === 'dark' ? Moon : Monitor;
  const label = LABEL[mode];

  return (
    <button
      type="button"
      className="pj-role-trigger"
      onClick={() => setMode(NEXT_MODE[mode])}
      title={`主题：${label}（点击切换）`}
      aria-label={`切换主题，当前 ${label}`}
    >
      <Icon className="pj-role-trigger-icon" />
      <span className="pj-role-trigger-label">{label}</span>
    </button>
  );
}
