import { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronDown, ShieldCheck, ShoppingBag, Cog, HardHat } from 'lucide-react';
import { useRole, ROLE_PROFILES, type UserRole } from '@/context/RoleContext';

const ROLE_ICONS: Record<UserRole, typeof ShieldCheck> = {
  admin: ShieldCheck,
  procurement: ShoppingBag,
  engineer: Cog,
  workshop_supervisor: HardHat,
  inspector: ShieldCheck,
};

export default function RoleSwitcher() {
  const { role, profile, setRole } = useRole();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const Icon = ROLE_ICONS[role];

  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, [open]);

  return (
    <div className="pj-role-switcher" ref={ref}>
      <button
        type="button"
        className="pj-role-trigger"
        onClick={() => setOpen(v => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        title="切换角色"
      >
        <Icon className="pj-role-trigger-icon" />
        <span className="pj-role-trigger-label">{profile.name}</span>
        <ChevronDown className={`pj-role-trigger-chevron ${open ? 'open' : ''}`} />
      </button>

      {open && (
        <div className="pj-role-dropdown" role="listbox">
          <div className="pj-role-dropdown-header">切换角色</div>
          {ROLE_PROFILES.map(p => {
            const ItemIcon = ROLE_ICONS[p.role];
            const active = p.role === role;
            return (
              <button
                key={p.role}
                type="button"
                role="option"
                aria-selected={active}
                className={`pj-role-option ${active ? 'active' : ''}`}
                onClick={() => { setRole(p.role); setOpen(false); navigate('/'); }}
              >
                <span className="pj-role-option-icon">
                  <ItemIcon />
                </span>
                <span className="pj-role-option-body">
                  <span className="pj-role-option-name">{p.name}</span>
                  <span className="pj-role-option-desc">{p.description}</span>
                </span>
                {active && <span className="pj-role-option-check">✓</span>}
              </button>
            );
          })}
          <div className="pj-role-dropdown-footer">接入 SSO 后由 token 决定角色</div>
        </div>
      )}
    </div>
  );
}
