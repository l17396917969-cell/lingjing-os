import '@testing-library/jest-dom'
import { vi } from 'vitest'

// jsdom 不实现 matchMedia，组件里用到媒体查询会崩（App.test 即栽在这）。补个最小 mock。
if (!window.matchMedia) {
  window.matchMedia = (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }) as unknown as MediaQueryList
}

vi.mock('reagraph', () => ({
  GraphCanvas: () => null,
  useSelection: () => ({
    selections: [],
    actives: [],
    onNodeClick: vi.fn(),
    onCanvasClick: vi.fn(),
  }),
  lightTheme: {
    canvas: { background: '#fff' },
    node: {
      fill: '#7CA0AB',
      activeFill: '#1DE9AC',
      opacity: 1,
      selectedOpacity: 1,
      inactiveOpacity: 0.2,
      label: { color: '#2A6475', stroke: '#fff', activeColor: '#1DE9AC' },
    },
    ring: { fill: '#D8E6EA', activeFill: '#1DE9AC' },
    edge: {
      fill: '#D8E6EA',
      activeFill: '#1DE9AC',
      opacity: 1,
      selectedOpacity: 1,
      inactiveOpacity: 0.1,
      label: { stroke: '#fff', color: '#2A6475', activeColor: '#1DE9AC', fontSize: 6 },
    },
    arrow: { fill: '#D8E6EA', activeFill: '#1DE9AC' },
    lasso: { border: '1px solid #55aaff', background: 'rgba(75, 160, 255, 0.1)' },
  },
  darkTheme: {},
}))
