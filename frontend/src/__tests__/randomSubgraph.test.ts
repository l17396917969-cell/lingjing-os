import { describe, it, expect } from 'vitest';
import {
  pickRandomConnectedSubgraph,
  isConnectedSubgraph,
  type SubgraphEdge,
  type SubgraphNode,
} from '@/utils/randomSubgraph';
import ontologyData from '@/data/ontology_schema.json';
import type { OntologySchema } from '@/types';

const schema = ontologyData as unknown as OntologySchema;

// Deterministic PRNG (mulberry32) for reproducible tests
function mulberry32(seed: number) {
  return () => {
    let t = (seed += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

describe('pickRandomConnectedSubgraph', () => {
  const nodes: SubgraphNode[] = [
    { id: 'A' },
    { id: 'B' },
    { id: 'C' },
    { id: 'D' },
    { id: 'E' },
    { id: 'F' }, // isolated
  ];
  const edges: SubgraphEdge[] = [
    { source: 'A', target: 'B' },
    { source: 'B', target: 'C' },
    { source: 'C', target: 'D' },
    { source: 'D', target: 'E' },
  ];

  it('returns empty when nodes is empty', () => {
    expect(pickRandomConnectedSubgraph([], [], 3)).toEqual([]);
  });

  it('returns empty when size <= 0', () => {
    expect(pickRandomConnectedSubgraph(nodes, edges, 0)).toEqual([]);
  });

  it('returns a single node when graph has no edges', () => {
    const result = pickRandomConnectedSubgraph(nodes, [], 4, mulberry32(1));
    expect(result.length).toBe(1);
    expect(nodes.map((n) => n.id)).toContain(result[0]);
  });

  it('produces a connected subgraph of requested size on a chain', () => {
    for (let seed = 1; seed <= 20; seed++) {
      const ids = pickRandomConnectedSubgraph(nodes, edges, 3, mulberry32(seed));
      expect(ids.length).toBe(3);
      expect(new Set(ids).size).toBe(3); // no duplicates
      expect(isConnectedSubgraph(ids, edges)).toBe(true);
      // never picks the isolated node F when we asked for >1
      expect(ids).not.toContain('F');
    }
  });

  it('caps result at component size when requested size is too large', () => {
    const tinyEdges: SubgraphEdge[] = [{ source: 'A', target: 'B' }];
    const ids = pickRandomConnectedSubgraph(
      [{ id: 'A' }, { id: 'B' }, { id: 'C' }],
      tinyEdges,
      10,
      mulberry32(7),
    );
    expect(ids.length).toBeLessThanOrEqual(2);
    expect(isConnectedSubgraph(ids, tinyEdges)).toBe(true);
  });

  it('produces connected subgraphs on the real ontology graph', () => {
    const realNodes = schema.nodes.map((n) => ({ id: n.id }));
    const realEdges = schema.edges.map((e) => ({ source: e.source, target: e.target }));
    for (let seed = 1; seed <= 10; seed++) {
      const ids = pickRandomConnectedSubgraph(realNodes, realEdges, 4, mulberry32(seed));
      expect(ids.length).toBeGreaterThanOrEqual(1);
      expect(ids.length).toBeLessThanOrEqual(4);
      expect(new Set(ids).size).toBe(ids.length);
      expect(isConnectedSubgraph(ids, realEdges)).toBe(true);
    }
  });
});

describe('isConnectedSubgraph', () => {
  const edges: SubgraphEdge[] = [
    { source: 'A', target: 'B' },
    { source: 'B', target: 'C' },
    { source: 'D', target: 'E' },
  ];

  it('treats single-node sets as connected', () => {
    expect(isConnectedSubgraph(['A'], edges)).toBe(true);
  });

  it('detects connected sets', () => {
    expect(isConnectedSubgraph(['A', 'B', 'C'], edges)).toBe(true);
  });

  it('detects disconnected sets', () => {
    expect(isConnectedSubgraph(['A', 'D'], edges)).toBe(false);
    expect(isConnectedSubgraph(['A', 'B', 'D', 'E'], edges)).toBe(false);
  });
});
