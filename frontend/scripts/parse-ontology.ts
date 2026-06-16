#!/usr/bin/env tsx
import { readFileSync, writeFileSync } from 'fs'
import { resolve } from 'path'
import { fileURLToPath } from 'url'

const __dirname = resolve(fileURLToPath(import.meta.url), '..')
const ROOT = resolve(__dirname, '..')
const CSV_PATH = resolve(ROOT, 'cypher_717536763921174528_result.csv')
const OUT_PATH = resolve(ROOT, 'src/data/ontology_schema.json')

interface OntologyNode {
  id: string
  label: string
  description: string
  group: string
  properties: Array<{api_name: string; display_name: string; data_type: string}>
}

interface OntologyLink {
  id: string
  label: string
  source: string
  target: string
  cardinality: string
  description?: string
}

// Assign color groups to objects
function getGroup(apiName: string): string {
  const groups: Record<string, string[]> = {
    engineering: ['PartDefinition', 'ProcessPlan', 'Operation', 'OperationStep', 'TechnicalSpecification', 'Template', 'FO', 'ChangeOrder', 'ConfigurationStandard'],
    supply_chain: ['PurchaseOrder', 'MaterialLot', 'MaterialItem', 'MaterialSupport', 'SupplyChainTracking', 'Supplier', 'MaterialShortageRecord', 'MaterialMovementEvent'],
    quality: ['QualityIssue', 'NonConformance', 'FaultCode'],
    production: ['WorkOrder', 'ManufacturingEvent', 'MBOM', 'AnnualPlan', 'PartPlan', 'StationPlan', 'ProductBOM'],
    facility: ['Station', 'WorkCenter', 'ProductionLine', 'Workshop', 'LogisticsPoint', 'LogisticsPath', 'SpatialPath'],
    product: ['ProductDefinition', 'ProductInstance', 'ProductModel', 'ProductFamily', 'AircraftModel', 'AircraftInstance', 'AirworthinessAuthority', 'StandardPart', 'PhysicalPart', 'Software'],
    people: ['Person', 'WorkTeam', 'OrganizationUnit', 'CertificationDocument'],
    equipment: ['Equipment', 'EquipmentFault', 'Tooling', 'Gauge', 'StationDeviceRequirement', 'StationToolingRequirement'],
    iot: ['AirSensor', 'AGVInstance'],
  }
  for (const [group, ids] of Object.entries(groups)) {
    if (ids.includes(apiName)) return group
  }
  return 'other'
}

function parseLine(line: string): any[] | null {
  const trimmed = line.trim()
  if (!trimmed) return null
  
  // Strip outer double-quotes and unescape ""
  let jsonStr = trimmed
  if (jsonStr.startsWith('"') && jsonStr.endsWith('"')) {
    jsonStr = jsonStr.slice(1, -1).replace(/""/g, '"')
  }
  
  try {
    return JSON.parse(jsonStr)
  } catch {
    return null
  }
}

const lines = readFileSync(CSV_PATH, 'utf-8').split('\n')

// Pass 1: Collect all ObjectDefs and their elementIds
const objById: Record<string, {api_name: string; display_name: string; description: string; lifecycle_status: string}> = {}
const linkById: Record<string, {api_name: string; display_name: string; description: string; cardinality: string}> = {}
const objProps: Record<string, Array<{api_name: string; display_name: string; data_type: string}>> = {}
const linkSources: Record<string, string> = {} // linkElementId -> objApiName
const linkTargets: Record<string, string> = {} // linkElementId -> objApiName

for (const line of lines) {
  const items = parseLine(line)
  if (!items) continue
  
  for (const item of items) {
    if (item.type === 'ObjectDef') {
      const p = item.properties
      objById[item.elementId] = {
        api_name: p.api_name,
        display_name: p.display_name,
        description: p.description || '',
        lifecycle_status: p.lifecycle_status
      }
    } else if (item.type === 'LinkDef') {
      const p = item.properties
      linkById[item.elementId] = {
        api_name: p.api_name,
        display_name: p.display_name,
        description: p.description || '',
        cardinality: p.cardinality
      }
    }
  }
}

// Pass 2: Collect relationships and properties
for (const line of lines) {
  const items = parseLine(line)
  if (!items) continue
  
  for (const item of items) {
    if (item.type === 'linkSourceType') {
      const linkApi = linkById[item.fromId]?.api_name
      const objApi = objById[item.toId]?.api_name
      if (linkApi && objApi) linkSources[item.fromId] = objApi
    } else if (item.type === 'linkTargetType') {
      const linkApi = linkById[item.fromId]?.api_name
      const objApi = objById[item.toId]?.api_name
      if (linkApi && objApi) linkTargets[item.fromId] = objApi
    }
  }
}

// Pass 3: Collect properties (hasProperty relationships)
for (const line of lines) {
  const items = parseLine(line)
  if (!items) continue
  
  let propObj: any = null
  let propDef: any = null
  let propEdge: any = null
  
  for (const item of items) {
    if (item.type === 'ObjectDef') propObj = item
    else if (item.type === 'PropertyDef') propDef = item
    else if (item.type === 'hasProperty') propEdge = item
  }
  
  if (propObj && propDef && propEdge) {
    const objApi = propObj.properties.api_name
    if (objApi && propObj.properties.lifecycle_status !== 'DEPRECATED') {
      if (!objProps[objApi]) objProps[objApi] = []
      const p = propDef.properties
      // Avoid duplicates
      if (!objProps[objApi].find(x => x.api_name === p.api_name)) {
        objProps[objApi].push({
          api_name: p.api_name,
          display_name: p.display_name,
          data_type: p.data_type || 'DT_STRING'
        })
      }
    }
  }
}

// Build nodes (filter DEPRECATED)
const nodes: OntologyNode[] = []
const seenNodes = new Set<string>()

for (const [, data] of Object.entries(objById)) {
  if (data.lifecycle_status === 'DEPRECATED') continue
  if (seenNodes.has(data.api_name)) continue
  seenNodes.add(data.api_name)
  
  nodes.push({
    id: data.api_name,
    label: data.display_name,
    description: data.description,
    group: getGroup(data.api_name),
    properties: objProps[data.api_name] || []
  })
}

// Add demo-only nodes
nodes.push({
  id: 'AirSensor',
  label: '环境传感器',
  description: '环境温湿度传感器，用于监控生产现场的温湿度条件',
  group: 'iot',
  properties: [
    { api_name: 'sensorId', display_name: '传感器ID', data_type: 'DT_STRING' },
    { api_name: 'humidity', display_name: '湿度(%)', data_type: 'DT_DOUBLE' },
    { api_name: 'temperature', display_name: '温度(°C)', data_type: 'DT_DOUBLE' },
    { api_name: 'location', display_name: '安装位置', data_type: 'DT_STRING' },
    { api_name: 'status', display_name: '状态', data_type: 'Status' },
    { api_name: 'updatedAt', display_name: '更新时间', data_type: 'DT_STRING' },
  ]
})

nodes.push({
  id: 'FaultCode',
  label: '故障代码',
  description: '质量问题的故障分类代码，用于标准化质量缺陷分类',
  group: 'quality',
  properties: [
    { api_name: 'code', display_name: '故障代码', data_type: 'DT_STRING' },
    { api_name: 'name', display_name: '故障名称', data_type: 'DT_STRING' },
    { api_name: 'category', display_name: '缺陷类别', data_type: 'DT_STRING' },
    { api_name: 'severity', display_name: '严重程度', data_type: 'DT_STRING' },
  ]
})

// Build links
const links: OntologyLink[] = []
const seenLinks = new Set<string>()

for (const [elemId, data] of Object.entries(linkById)) {
  const source = linkSources[elemId]
  const target = linkTargets[elemId]
  if (!source || !target) continue
  if (seenLinks.has(data.api_name)) continue
  seenLinks.add(data.api_name)
  
  links.push({
    id: data.api_name,
    label: data.display_name,
    source,
    target,
    cardinality: data.cardinality,
    description: data.description
  })
}

// Add demo-only links
links.push(
  { id: 'monitorsEnvironmentOf', label: '传感器监控站位', source: 'AirSensor', target: 'Station', cardinality: 'ONE_TO_ONE' },
  { id: 'hasFaultCode', label: '质量问题有故障代码', source: 'QualityIssue', target: 'FaultCode', cardinality: 'ONE_TO_ONE' },
  { id: 'correlatesWith', label: '环境与质量关联', source: 'AirSensor', target: 'QualityIssue', cardinality: 'ONE_TO_MANY' },
)

const schema = { nodes, links }
writeFileSync(OUT_PATH, JSON.stringify(schema, null, 2))

console.log(`✓ Generated ontology_schema.json`)
console.log(`  Nodes: ${nodes.length} (expect 55)`)
console.log(`  Links: ${links.length} (expect 118)`)
console.log(`  Demo nodes: AirSensor=${nodes.some(n=>n.id==='AirSensor')}, FaultCode=${nodes.some(n=>n.id==='FaultCode')}`)
console.log(`  Deprecated (ProductBOM): ${nodes.some(n=>n.id==='ProductBOM') ? 'FOUND (BAD)' : 'filtered out (good)'}`)
