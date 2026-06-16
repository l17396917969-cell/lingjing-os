import React from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowLeft, PackageSearch, ShieldAlert, Truck, BadgeCheck, Wrench, Thermometer } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { FactoryApp } from '@/types/app';
import type { EventDetail } from '@/hooks/useEventDetail';

const ICON_MAP: Record<string, LucideIcon> = {
  'package-search': PackageSearch,
  'shield-alert': ShieldAlert,
  'truck': Truck,
  'badge-check': BadgeCheck,
  'wrench': Wrench,
  'thermometer': Thermometer,
};

const PRIORITY_LABEL: Record<string, string> = {
  high: 'P1', medium: 'P2', low: 'P3',
};

const PRIORITY_BADGE: Record<string, string> = {
  high: 'pj-library-badge pj-library-badge--high',
  medium: 'pj-library-badge',
  low: 'pj-library-badge pj-library-badge--neutral',
};

interface EventLoopHeaderProps {
  app: FactoryApp | null;
  eventDetail: EventDetail | null;
  loading?: boolean;
}

export const EventLoopHeader: React.FC<EventLoopHeaderProps> = ({
  app,
  eventDetail,
  loading,
}) => {
  const navigate = useNavigate();
  const Icon = app ? (ICON_MAP[app.icon] || PackageSearch) : PackageSearch;

  return (
    <div className="glass-panel pj-el-header">
      <motion.button
        whileHover={{ scale: 1.1 }}
        onClick={() => navigate(-1)}
        className="btn btn-ghost btn-icon btn-sm"
        style={{ flexShrink: 0 }}
      >
        <ArrowLeft size={18} />
      </motion.button>

      <Icon size={18} style={{ color: 'var(--theme-primary)', flexShrink: 0 }} />

      <span className="pj-el-header__title">
        {loading ? '加载中...' : (eventDetail?.title ?? app?.name ?? '事件处理')}
      </span>

      {eventDetail && !loading && (
        <div className="pj-el-header__chips">
          {eventDetail.priority && (
            <span className={PRIORITY_BADGE[eventDetail.priority] ?? 'pj-library-badge pj-library-badge--neutral'}>
              {PRIORITY_LABEL[eventDetail.priority] ?? eventDetail.priority}
            </span>
          )}
          {eventDetail.status && (
            <span className="pj-library-status-tag status-processing">{eventDetail.status}</span>
          )}
          {eventDetail.ontologyNode && (
            <span className="pj-el-ontology-chip">{eventDetail.ontologyNode}</span>
          )}
          {eventDetail.suggestedOwner && (
            <span className="pj-el-header__meta-text">责任：{eventDetail.suggestedOwner}</span>
          )}
        </div>
      )}
    </div>
  );
};
