import type { ReactNode } from 'react';

interface WorkbenchLayoutProps {
  leftSlot: ReactNode;
  rightSlot: ReactNode;
}

export default function WorkbenchLayout({ leftSlot, rightSlot }: WorkbenchLayoutProps) {
  return (
    <div className="pj-wb2-layout">
      <main className="pj-wb2-left">{leftSlot}</main>
      <aside className="pj-wb2-right">{rightSlot}</aside>
    </div>
  );
}
