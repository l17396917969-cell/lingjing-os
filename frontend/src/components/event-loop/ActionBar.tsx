import React, { useState } from 'react';
import { ShoppingCart, CheckCircle, XCircle, Loader2 } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { EventInstance } from '@/types/app';
import type { EventAction } from '@/config/eventActions';

const ICON_MAP: Record<string, LucideIcon> = {
  ShoppingCart,
  CheckCircle,
  XCircle,
};

const VARIANT_CLASS: Record<string, string> = {
  primary: 'btn btn-primary btn-sm',
  secondary: 'btn btn-secondary btn-sm',
  danger: 'btn btn-danger btn-sm',
};

interface ActionBarProps {
  actions: EventAction[];
  event: EventInstance;
  disabled?: boolean;
}

interface ActionState {
  status: 'idle' | 'loading' | 'success' | 'error';
  message?: string;
}

export const ActionBar: React.FC<ActionBarProps> = ({ actions, event, disabled }) => {
  const [states, setStates] = useState<Record<string, ActionState>>({});

  const getState = (id: string): ActionState => states[id] ?? { status: 'idle' };

  const handleAction = async (action: EventAction) => {
    if (getState(action.id).status === 'loading') return;
    setStates((prev) => ({ ...prev, [action.id]: { status: 'loading' } }));
    const result = await action.handler(event);
    setStates((prev) => ({
      ...prev,
      [action.id]: { status: result.ok ? 'success' : 'error', message: result.message },
    }));
  };

  return (
    <div className="pj-el-action-bar">
      {actions.map((action) => {
        const state = getState(action.id);
        const Icon = action.iconName ? ICON_MAP[action.iconName] : null;
        const isLoading = state.status === 'loading';
        const isDone = state.status === 'success';
        const isErr = state.status === 'error';

        const extraClass = isDone
          ? 'btn-success'
          : isErr
          ? 'btn-error'
          : '';

        return (
          <div key={action.id} className="pj-el-action-item">
            <button
              className={`${VARIANT_CLASS[action.variant]} ${extraClass} pj-el-action-btn-full`}
              disabled={disabled || isLoading || isDone}
              onClick={() => void handleAction(action)}
            >
              {isLoading ? (
                <Loader2 size={13} className="pj-el-spin" />
              ) : Icon ? (
                <Icon size={13} />
              ) : null}
              <span>
                {isLoading ? '处理中...'
                  : isDone ? (state.message ?? action.label)
                  : action.label}
              </span>
            </button>
            {isErr && state.message && (
              <p className="pj-el-action-error">{state.message}</p>
            )}
          </div>
        );
      })}
    </div>
  );
};
