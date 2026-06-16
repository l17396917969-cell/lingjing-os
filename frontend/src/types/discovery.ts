import type { FactoryApp, EventInstance } from './app'

export type DiscoveryLineType = 'info' | 'analysis' | 'discovery' | 'cypher'

export interface DiscoveryLine {
  text: string
  type: DiscoveryLineType
  /** Ontology node IDs to highlight when this line is reached */
  highlightNodes?: string[]
}

export interface AIDiscovery {
  lines: DiscoveryLine[]
  cypherQuery: string
  generatedApp: FactoryApp
  /** Pre-defined event instances for the generated app */
  presetEvents?: EventInstance[]
}
