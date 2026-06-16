export type SubwayNodeStatus = 'completed' | 'in-progress' | 'pending'

export interface SubwayNode {
  id: string
  label: string
  system: string
  status: SubwayNodeStatus
  externalUrl?: string
}

export interface SubwayMap {
  nodes: SubwayNode[]
}

export interface FactoryApp {
  id: string
  name: string
  icon: string
  color: string
  badge?: number
  ontologyNodes: string[]
  subwayMap: SubwayMap
  externalUrl?: string
}

export interface EventInstanceField {
  api_name: string
  display_name: string
  data_type: string
  value: string | number | boolean
}

export interface EventInstance {
  id: string
  appId: string
  title: string
  timestamp: string
  priority: 'high' | 'medium' | 'low'
  fields: Record<string, EventInstanceField[]>
  subwayMap: SubwayMap
}
