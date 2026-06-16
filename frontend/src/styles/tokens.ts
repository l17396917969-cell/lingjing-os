/**
 * Design Tokens for Factory OS
 * Color palette, glass effects, and glow shadows
 */

export const colors = {
  factoryCyan: '#0066CC',
  factoryBlue: '#0066CC',
  factoryPurple: '#4338CA',
  machineGreen: '#00A383',
  factoryAmber: '#D97706',
  factoryRed: '#DC2626',
  factoryPink: '#ec4899',
}

/**
 * Node group colors for ontology visualization
 * Maps node group types to their display colors
 */
export const nodeGroupColors: Record<string, string> = {
  // ObjectTypeDef groups
  engineering: '#06b6d4',      // Cyan
  supply_chain: '#22c55e',     // Green
  quality: '#ef4444',          // Red
  production: '#3b82f6',       // Blue
  facility: '#6b7280',         // Gray
  product: '#8b5cf6',          // Purple
  people: '#ec4899',           // Pink
  equipment: '#f59e0b',        // Amber
  iot: '#fbbf24',              // Yellow
  // Proto definition type groups
  link: '#f97316',             // Orange — LinkTypeDef
  property: '#94a3b8',         // Slate  — PropertyDef
  interface: '#14b8a6',        // Teal   — InterfaceTypeDef
  action: '#e879f9',           // Fuchsia — ActionTypeDef
}

/**
 * Glass effect opacity levels
 * Use with Tailwind classes: bg-white/5, bg-white/10, bg-black/30
 */
export const glass = {
  light: 'bg-[rgba(28,102,196,0.05)]',
  medium: 'bg-[rgba(28,102,196,0.08)]',
  dark: 'bg-[rgba(28,102,196,0.15)]',
}

/**
 * Glow shadow effects for neon-style highlights
 * Use with Tailwind's shadow utilities or custom box-shadow
 */
export const glow = {
  cyan: '0 0 12px rgba(0, 102, 204, 0.3)',
  blue: '0 0 12px rgba(0, 102, 204, 0.3)',
  green: '0 0 12px rgba(0, 163, 131, 0.3)',
}
