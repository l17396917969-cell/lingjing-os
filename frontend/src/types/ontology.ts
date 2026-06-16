/**
 * Node type discriminators matching proto OntologyRegistry fields:
 *   object_types, link_types, shared_property_types, interface_types, action_types
 */
export type OntologyNodeType =
  | 'ObjectTypeDef'
  | 'LinkTypeDef'
  | 'PropertyDef'
  | 'InterfaceTypeDef'
  | 'ActionTypeDef'

/**
 * Edge type discriminators matching proto relationships:
 *   linkSource/linkTarget  — LinkTypeDef endpoints
 *   implementsInterface    — ObjectTypeDef → InterfaceTypeDef
 *   requiresProperty       — InterfaceTypeDef → PropertyDef
 */
export type OntologyEdgeType =
  | 'linkSource'
  | 'linkTarget'
  | 'implementsInterface'
  | 'requiresProperty'

export interface OntologySchemaNode {
  id: string
  label: string
  description: string
  nodeType: OntologyNodeType
  group: string
  /** Only for ObjectTypeDef: inline property list */
  properties?: Array<{ api_name: string; display_name: string; data_type: string }>
  /** Only for LinkTypeDef */
  cardinality?: string
  /** Only for ActionTypeDef */
  parameters?: Array<{ api_name: string; display_name: string; required: boolean }>
}

export interface OntologySchemaEdge {
  id: string
  source: string
  target: string
  edgeType: OntologyEdgeType
  label: string
}

export interface OntologySchema {
  nodes: OntologySchemaNode[]
  edges: OntologySchemaEdge[]
}
