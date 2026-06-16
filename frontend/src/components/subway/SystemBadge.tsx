import React from 'react';

const SYSTEM_COLORS: Record<string, string> = {
  MES: 'bg-blue-500/15 text-blue-700 border-blue-600/25',
  WMS: 'bg-green-500/15 text-green-700 border-green-600/25',
  ERP: 'bg-orange-500/15 text-orange-700 border-orange-600/25',
  QMS: 'bg-red-500/15 text-red-700 border-red-600/25',
  IoT: 'bg-yellow-500/15 text-yellow-700 border-yellow-600/25',
  EAM: 'bg-amber-500/15 text-amber-700 border-amber-600/25',
  HRMS: 'bg-pink-500/15 text-pink-700 border-pink-600/25',
   'AGV-RCS': 'bg-[#0066CC]/15 text-[#0066CC] border-[#0066CC]/25',
  AI: 'bg-purple-500/15 text-purple-700 border-purple-600/25',
  BMS: 'bg-teal-500/15 text-teal-700 border-teal-600/25',
};

interface SystemBadgeProps {
  system: string;
}

export const SystemBadge: React.FC<SystemBadgeProps> = ({ system }) => {
  const colorClass = SYSTEM_COLORS[system] || 'bg-gray-500/15 text-gray-700 border-gray-600/25';
  
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${colorClass}`}>
      {system}
    </span>
  );
};
