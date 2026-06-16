import { describe, it, expect } from 'vitest'
import ontologyData from '../data/ontology_schema.json'
import { OntologySchema } from '../types'

const schema = ontologyData as unknown as OntologySchema

describe('Ontology Schema', () => {
  it('has expected total node count', () => {
    expect(schema.nodes.length).toBe(239)
  })

  it('has expected edge count', () => {
    expect(schema.edges.length).toBe(308)
  })

  it('nodes have required fields', () => {
    for (const node of schema.nodes) {
      expect(node).toHaveProperty('id')
      expect(node).toHaveProperty('label')
      expect(node).toHaveProperty('description')
      expect(node).toHaveProperty('group')
      expect(node).toHaveProperty('nodeType')
    }
  })

  it('edges have required fields', () => {
    for (const edge of schema.edges) {
      expect(edge).toHaveProperty('id')
      expect(edge).toHaveProperty('label')
      expect(edge).toHaveProperty('source')
      expect(edge).toHaveProperty('target')
      expect(edge).toHaveProperty('edgeType')
    }
  })

  it('includes demo-only nodes AirSensor and FaultCode', () => {
    const nodeIds = schema.nodes.map(n => n.id)
    expect(nodeIds).toContain('AirSensor')
    expect(nodeIds).toContain('FaultCode')
  })

  it('excludes deprecated ProductBOM', () => {
    const nodeIds = schema.nodes.map(n => n.id)
    expect(nodeIds).not.toContain('ProductBOM')
  })
})
