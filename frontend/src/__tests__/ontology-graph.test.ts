import { describe, it, expect } from 'vitest'
import ontologyData from '../data/ontology_schema.json'
import { OntologySchema } from '../types'

const schema = ontologyData as unknown as OntologySchema

describe('Ontology Graph Data — matches proto OntologyRegistry', () => {
  const nodeIds = new Set(schema.nodes.map((n) => n.id))

  it('should contain all 5 proto definition node types', () => {
    const types = new Set(schema.nodes.map((n) => n.nodeType))
    expect(types).toContain('ObjectTypeDef')
    expect(types).toContain('LinkTypeDef')
    expect(types).toContain('PropertyDef')
    expect(types).toContain('InterfaceTypeDef')
    expect(types).toContain('ActionTypeDef')
  })

  it('should have correct node counts per type', () => {
    const count = (t: string) => schema.nodes.filter((n) => n.nodeType === t).length
    expect(count('ObjectTypeDef')).toBeGreaterThanOrEqual(54)
    expect(count('LinkTypeDef')).toBeGreaterThanOrEqual(115)
    expect(count('PropertyDef')).toBeGreaterThanOrEqual(50)
    expect(count('InterfaceTypeDef')).toBe(11)
    expect(count('ActionTypeDef')).toBe(5)
  })

  it('should contain all 4 proto edge types', () => {
    const types = new Set(schema.edges.map((e) => e.edgeType))
    expect(types).toContain('linkSource')
    expect(types).toContain('linkTarget')
    expect(types).toContain('implementsInterface')
    expect(types).toContain('requiresProperty')
  })

  it('every edge source and target should reference an existing node', () => {
    for (const edge of schema.edges) {
      expect(nodeIds.has(edge.source)).toBe(true)
      expect(nodeIds.has(edge.target)).toBe(true)
    }
  })

  it('linkSource and linkTarget should come in pairs for each LinkTypeDef', () => {
    const linkNodes = schema.nodes.filter((n) => n.nodeType === 'LinkTypeDef')
    for (const ln of linkNodes) {
      const hasSrc = schema.edges.some((e) => e.edgeType === 'linkSource' && e.target === ln.id)
      const hasTgt = schema.edges.some((e) => e.edgeType === 'linkTarget' && e.source === ln.id)
      expect(hasSrc).toBe(true)
      expect(hasTgt).toBe(true)
    }
  })

  it('implementsInterface edges should go from ObjectTypeDef to InterfaceTypeDef', () => {
    const objectIds = new Set(schema.nodes.filter((n) => n.nodeType === 'ObjectTypeDef').map((n) => n.id))
    const ifaceIds = new Set(schema.nodes.filter((n) => n.nodeType === 'InterfaceTypeDef').map((n) => n.id))
    for (const edge of schema.edges.filter((e) => e.edgeType === 'implementsInterface')) {
      expect(objectIds.has(edge.source)).toBe(true)
      expect(ifaceIds.has(edge.target)).toBe(true)
    }
  })

  it('requiresProperty edges should go from InterfaceTypeDef to PropertyDef', () => {
    const ifaceIds = new Set(schema.nodes.filter((n) => n.nodeType === 'InterfaceTypeDef').map((n) => n.id))
    const propIds = new Set(schema.nodes.filter((n) => n.nodeType === 'PropertyDef').map((n) => n.id))
    for (const edge of schema.edges.filter((e) => e.edgeType === 'requiresProperty')) {
      expect(ifaceIds.has(edge.source)).toBe(true)
      expect(propIds.has(edge.target)).toBe(true)
    }
  })
})
