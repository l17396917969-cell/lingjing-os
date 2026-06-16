#!/usr/bin/env tsx
/**
 * Generate ontology_schema.json from the validated ontology model.
 * Produces nodes for all 5 proto definition types and edges for all relationships.
 *
 * Usage: npx tsx scripts/generate-schema.ts
 */
import { readFileSync, writeFileSync } from 'fs'
import { resolve } from 'path'
import { fileURLToPath } from 'url'

const __dirname = resolve(fileURLToPath(import.meta.url), '..')
const ROOT = resolve(__dirname, '..')
const MODEL_PATH = resolve(ROOT, 'input/ontology_model_validated_20260130.json')
const OUT_PATH = resolve(ROOT, 'src/data/ontology_schema.json')

const model = JSON.parse(readFileSync(MODEL_PATH, 'utf-8'))

// --- Group assignment for ObjectTypeDef ---
const groupMap: Record<string, string[]> = {
  engineering: ['PartDefinition', 'ProcessPlan', 'Operation', 'OperationStep', 'TechnicalSpecification', 'Template', 'FO', 'ChangeOrder', 'ConfigurationStandard'],
  supply_chain: ['PurchaseOrder', 'MaterialLot', 'MaterialItem', 'MaterialSupport', 'SupplyChainTracking', 'Supplier', 'MaterialShortageRecord', 'MaterialMovementEvent'],
  quality: ['QualityIssue', 'NonConformance', 'FaultCode'],
  production: ['WorkOrder', 'ManufacturingEvent', 'MBOM', 'AnnualPlan', 'PartPlan', 'StationPlan'],
  facility: ['Station', 'WorkCenter', 'ProductionLine', 'Workshop', 'LogisticsPoint', 'LogisticsPath', 'SpatialPath'],
  product: ['ProductDefinition', 'ProductInstance', 'ProductModel', 'ProductFamily', 'AircraftModel', 'AircraftInstance', 'AirworthinessAuthority', 'StandardPart', 'PhysicalPart', 'Software'],
  people: ['Person', 'WorkTeam', 'OrganizationUnit', 'CertificationDocument'],
  equipment: ['Equipment', 'EquipmentFault', 'Tooling', 'Gauge', 'StationDeviceRequirement', 'StationToolingRequirement'],
  iot: ['AirSensor', 'AGVInstance'],
}

function getGroup(apiName: string): string {
  for (const [group, ids] of Object.entries(groupMap)) {
    if (ids.includes(apiName)) return group
  }
  return 'other'
}

// ============ Build Nodes ============

interface SchemaNode {
  id: string
  label: string
  description: string
  nodeType: string
  group: string
  properties?: Array<{ api_name: string; display_name: string; data_type: string }>
  cardinality?: string
  parameters?: Array<{ api_name: string; display_name: string; required: boolean }>
}

interface SchemaEdge {
  id: string
  source: string
  target: string
  edgeType: string
  label: string
}

const nodes: SchemaNode[] = []
const edges: SchemaEdge[] = []

// 1. ObjectTypeDef
for (const [rid, obj] of Object.entries(model.object_types) as [string, any][]) {
  if (obj.lifecycle_status === 'DEPRECATED') continue
  const props = Object.values(obj.property_types || {}) as any[]
  nodes.push({
    id: rid,
    label: obj.display_name,
    description: obj.description || '',
    nodeType: 'ObjectTypeDef',
    group: getGroup(rid),
    properties: props.map((p: any) => ({
      api_name: p.api_name,
      display_name: p.display_name,
      data_type: p.data_type || 'DT_STRING',
    })),
  })
}

// Demo-only ObjectTypeDefs not in validated model
if (!model.object_types['AirSensor']) {
  nodes.push({
    id: 'AirSensor',
    label: '环境传感器',
    description: '环境温湿度传感器',
    nodeType: 'ObjectTypeDef',
    group: 'iot',
    properties: [
      { api_name: 'sensorId', display_name: '传感器ID', data_type: 'DT_STRING' },
      { api_name: 'humidity', display_name: '湿度(%)', data_type: 'DT_DOUBLE' },
      { api_name: 'temperature', display_name: '温度(°C)', data_type: 'DT_DOUBLE' },
    ],
  })
}
if (!model.object_types['FaultCode']) {
  nodes.push({
    id: 'FaultCode',
    label: '故障代码',
    description: '质量问题的故障分类代码',
    nodeType: 'ObjectTypeDef',
    group: 'quality',
    properties: [
      { api_name: 'code', display_name: '故障代码', data_type: 'DT_STRING' },
      { api_name: 'name', display_name: '故障名称', data_type: 'DT_STRING' },
    ],
  })
}

// 2. LinkTypeDef
for (const [rid, link] of Object.entries(model.link_types) as [string, any][]) {
  if (link.lifecycle_status === 'DEPRECATED') continue
  nodes.push({
    id: `link:${rid}`,
    label: link.display_name,
    description: link.description || '',
    nodeType: 'LinkTypeDef',
    group: 'link',
    cardinality: link.cardinality,
  })
  // linkSource edge
  const srcObj = link.source_object_type_rid
  if (srcObj) {
    edges.push({
      id: `linkSource:${rid}`,
      source: srcObj,
      target: `link:${rid}`,
      edgeType: 'linkSource',
      label: '源类型',
    })
  }
  // linkTarget edge
  const tgtObj = link.target_object_type_rid
  if (tgtObj) {
    edges.push({
      id: `linkTarget:${rid}`,
      source: `link:${rid}`,
      target: tgtObj,
      edgeType: 'linkTarget',
      label: '目标类型',
    })
  }
}

// Demo-only links
if (!model.link_types['monitorsEnvironmentOf']) {
  nodes.push({ id: 'link:monitorsEnvironmentOf', label: '传感器监控站位', description: '', nodeType: 'LinkTypeDef', group: 'link', cardinality: 'ONE_TO_ONE' })
  edges.push({ id: 'linkSource:monitorsEnvironmentOf', source: 'AirSensor', target: 'link:monitorsEnvironmentOf', edgeType: 'linkSource', label: '源类型' })
  edges.push({ id: 'linkTarget:monitorsEnvironmentOf', source: 'link:monitorsEnvironmentOf', target: 'Station', edgeType: 'linkTarget', label: '目标类型' })
}
if (!model.link_types['hasFaultCode']) {
  nodes.push({ id: 'link:hasFaultCode', label: '质量问题有故障代码', description: '', nodeType: 'LinkTypeDef', group: 'link', cardinality: 'ONE_TO_ONE' })
  edges.push({ id: 'linkSource:hasFaultCode', source: 'QualityIssue', target: 'link:hasFaultCode', edgeType: 'linkSource', label: '源类型' })
  edges.push({ id: 'linkTarget:hasFaultCode', source: 'link:hasFaultCode', target: 'FaultCode', edgeType: 'linkTarget', label: '目标类型' })
}
if (!model.link_types['correlatesWith']) {
  nodes.push({ id: 'link:correlatesWith', label: '环境与质量关联', description: '', nodeType: 'LinkTypeDef', group: 'link', cardinality: 'ONE_TO_MANY' })
  edges.push({ id: 'linkSource:correlatesWith', source: 'AirSensor', target: 'link:correlatesWith', edgeType: 'linkSource', label: '源类型' })
  edges.push({ id: 'linkTarget:correlatesWith', source: 'link:correlatesWith', target: 'QualityIssue', edgeType: 'linkTarget', label: '目标类型' })
}

// 3. PropertyDef (shared)
for (const [rid, prop] of Object.entries(model.shared_property_types) as [string, any][]) {
  if (prop.lifecycle_status === 'DEPRECATED') continue
  nodes.push({
    id: `prop:${rid}`,
    label: prop.display_name,
    description: prop.description || '',
    nodeType: 'PropertyDef',
    group: 'property',
  })
}

// 4. InterfaceTypeDef
for (const [rid, iface] of Object.entries(model.interface_types) as [string, any][]) {
  if (iface.lifecycle_status === 'DEPRECATED') continue
  nodes.push({
    id: rid,
    label: iface.display_name,
    description: iface.description || '',
    nodeType: 'InterfaceTypeDef',
    group: 'interface',
  })

  // requiresProperty edges
  const reqProps = iface.required_shared_property_type_rids || []
  for (const propRid of reqProps) {
    edges.push({
      id: `requiresProperty:${rid}:${propRid}`,
      source: rid,
      target: `prop:${propRid}`,
      edgeType: 'requiresProperty',
      label: '需要属性',
    })
  }
}

// 5. ActionTypeDef
for (const [rid, action] of Object.entries(model.action_types) as [string, any][]) {
  if (action.lifecycle_status === 'DEPRECATED') continue
  const params = (action.parameters || []).map((p: any) => ({
    api_name: p.api_name,
    display_name: p.display_name || p.api_name,
    required: p.required ?? false,
  }))
  nodes.push({
    id: `action:${rid}`,
    label: action.display_name,
    description: action.description || '',
    nodeType: 'ActionTypeDef',
    group: 'action',
    parameters: params,
  })
}

// implementsInterface edges (ObjectTypeDef → InterfaceTypeDef)
for (const [rid, obj] of Object.entries(model.object_types) as [string, any][]) {
  if (obj.lifecycle_status === 'DEPRECATED') continue
  const ifaces = obj.implements_interface_type_rids || []
  for (const ifaceRid of ifaces) {
    edges.push({
      id: `implementsInterface:${rid}:${ifaceRid}`,
      source: rid,
      target: ifaceRid,
      edgeType: 'implementsInterface',
      label: '实现接口',
    })
  }
}

const schema = { nodes, edges }
writeFileSync(OUT_PATH, JSON.stringify(schema, null, 2))

// Stats
const byType = (t: string) => nodes.filter(n => n.nodeType === t).length
const byEdge = (t: string) => edges.filter(e => e.edgeType === t).length

console.log(`✓ Generated ontology_schema.json`)
console.log(`  Nodes: ${nodes.length} total`)
console.log(`    ObjectTypeDef:    ${byType('ObjectTypeDef')}`)
console.log(`    LinkTypeDef:      ${byType('LinkTypeDef')}`)
console.log(`    PropertyDef:      ${byType('PropertyDef')}`)
console.log(`    InterfaceTypeDef: ${byType('InterfaceTypeDef')}`)
console.log(`    ActionTypeDef:    ${byType('ActionTypeDef')}`)
console.log(`  Edges: ${edges.length} total`)
console.log(`    linkSource:           ${byEdge('linkSource')}`)
console.log(`    linkTarget:           ${byEdge('linkTarget')}`)
console.log(`    implementsInterface:  ${byEdge('implementsInterface')}`)
console.log(`    requiresProperty:     ${byEdge('requiresProperty')}`)
