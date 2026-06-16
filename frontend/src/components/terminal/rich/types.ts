export interface TableBlock {
  type: 'table';
  title: string;
  columns: string[];
  rows: (string | number)[][];
}

export interface ChartBlock {
  type: 'chart';
  chartType: 'bar' | 'pie' | 'line';
  title: string;
  data: Record<string, string | number>[];
}

export interface ProgressItem {
  label: string;
  current: number;
  max: number;
  threshold?: number;
}

export interface ProgressBlock {
  type: 'progress';
  title: string;
  items: ProgressItem[];
}

export interface CardItem {
  id: string;
  title: string;
  subtitle?: string;
  status: string;
  statusColor?: string;
  fields: Record<string, string>;
}

export interface CardsBlock {
  type: 'cards';
  title: string;
  items: CardItem[];
}

export interface ActionItem {
  label: string;
  tool: string;
  args: Record<string, unknown>;
  variant?: 'primary' | 'secondary' | 'danger';
}

export interface ActionButtonsBlock {
  type: 'action_buttons';
  actions: ActionItem[];
}

export type RichBlock = TableBlock | ChartBlock | ProgressBlock | CardsBlock | ActionButtonsBlock;
