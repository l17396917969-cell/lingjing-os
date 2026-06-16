/**
 * Pick a random connected subgraph of `size` nodes from an undirected graph.
 * Guarantees the returned ids form a single connected component.
 * Falls back to a single random node when the graph has no edges.
 */
export interface SubgraphNode {
  id: string;
}

export interface SubgraphEdge {
  source: string;
  target: string;
}

export function pickRandomConnectedSubgraph(
  nodes: SubgraphNode[],
  edges: SubgraphEdge[],
  size: number,
  rand: () => number = Math.random,
): string[] {
  if (nodes.length === 0 || size <= 0) return [];

  const nbr = new Map<string, string[]>();
  for (const e of edges) {
    if (!nbr.has(e.source)) nbr.set(e.source, []);
    if (!nbr.has(e.target)) nbr.set(e.target, []);
    nbr.get(e.source)!.push(e.target);
    nbr.get(e.target)!.push(e.source);
  }

  const seedCandidates = nodes.filter((n) => (nbr.get(n.id)?.length ?? 0) > 0);
  if (seedCandidates.length === 0) {
    return [nodes[Math.floor(rand() * nodes.length)].id];
  }

  const seed = seedCandidates[Math.floor(rand() * seedCandidates.length)].id;
  const visited = new Set<string>([seed]);
  const frontier = [seed];

  while (visited.size < size && frontier.length > 0) {
    const idx = Math.floor(rand() * frontier.length);
    const cur = frontier[idx];
    const candidates = (nbr.get(cur) ?? []).filter((n) => !visited.has(n));
    if (candidates.length === 0) {
      frontier.splice(idx, 1);
      continue;
    }
    const next = candidates[Math.floor(rand() * candidates.length)];
    visited.add(next);
    frontier.push(next);
  }
  return [...visited];
}

/**
 * Verify that the given node ids form a single connected component
 * in the provided edge set. Useful for tests/assertions.
 */
export function isConnectedSubgraph(ids: string[], edges: SubgraphEdge[]): boolean {
  if (ids.length <= 1) return true;
  const idSet = new Set(ids);
  const nbr = new Map<string, string[]>();
  for (const e of edges) {
    if (!idSet.has(e.source) || !idSet.has(e.target)) continue;
    if (!nbr.has(e.source)) nbr.set(e.source, []);
    if (!nbr.has(e.target)) nbr.set(e.target, []);
    nbr.get(e.source)!.push(e.target);
    nbr.get(e.target)!.push(e.source);
  }
  const visited = new Set<string>();
  const stack = [ids[0]];
  while (stack.length > 0) {
    const cur = stack.pop()!;
    if (visited.has(cur)) continue;
    visited.add(cur);
    for (const n of nbr.get(cur) ?? []) {
      if (!visited.has(n)) stack.push(n);
    }
  }
  return visited.size === ids.length;
}
