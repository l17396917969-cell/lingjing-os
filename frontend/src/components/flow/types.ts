/**
 * Shared types for flow execution visualization and editor.
 * Mirrors backend workflow_engine/models.py and connectors.py.
 */

/** Parameter definition for node inputs. */
export interface ParamDef {
  name: string
  type?: 'text' | 'number' | 'date' | 'boolean' | 'object_array'
  source?: string // ${node_id.field}
  default?: unknown
}

/** Global variable declaration. */
export interface GlobalVarDef {
  name: string
  type?: 'text' | 'number' | 'date' | 'boolean' | 'object_array'
  default?: unknown
}

/** Connector config safe for flow JSON (no secrets). */
export interface FlowConnectorConfig {
  connector_type: 'sql' | 'rest_api'
  timeout_ms?: number
  retry_count?: number
  method_id?: string
  param_overrides?: Record<string, string>
}

/** Full connector config — registry only, not in flow JSON. */
export interface ConnectorConfig {
  connector_id: string
  name: string
  connector_type: 'sql' | 'rest_api'
  connection_string?: string
  base_url?: string
  auth?: Record<string, unknown>
  timeout_ms: number
  retry_count: number
  methods: ConnectorMethod[]
}

export interface ConnectorMethod {
  method_id: string
  sql?: string
  url?: string
  http_method?: string
  body?: unknown
}

/** A single node in a flow definition. */
export interface FlowNodeDef {
  id: string
  type: 'start' | 'end' | 'action' | 'connector' | 'sub_flow' | 'set_variable'
  name: string
  action?: string
  ref?: string
  connector_config?: FlowConnectorConfig
  target_workflow_id?: string
  inputs?: ParamDef[] | Record<string, string>
}

/** An edge in a flow definition. */
export interface FlowEdgeDef {
  from: string
  to: string
  condition?: string
  label?: string
  order: number
}

/** Complete flow definition. */
export interface FlowDefinition {
  workflow_id: string
  version: number
  name: string
  category: string
  nodes: FlowNodeDef[]
  edges: FlowEdgeDef[]
  globals?: GlobalVarDef[]
}

/** Engine execution step (from wf_result.steps or derived from tracking). */
export interface EngineStep {
  node_id: string
  node_type: string
  status: StepStatus
  input?: Record<string, unknown>
  output?: Record<string, unknown>
  error?: string
}

/** Node detail in execution report. */
export interface NodeDetail {
  node_id: string
  node_name: string
  node_type: string
  status: 'completed' | 'failed' | 'running' | 'skipped'
  input: Record<string, unknown>
  output: Record<string, unknown>
  error: string | null
  duration_ms: number
}

/** Full execution report from engine. */
export interface ExecutionReport {
  workflow_id: string
  category: string
  status: 'completed' | 'failed'
  steps_count: number
  completed_count: number
  failed_count: number
  skipped_count: number
  total_duration_ms: number
  node_details: NodeDetail[]
  error: string | null
  timestamp: string
}

/** Node status derived from engine steps. */
export type StepStatus = 'pending' | 'running' | 'completed' | 'failed'

/** Props for FlowExecutionView. */
export interface FlowExecutionViewProps {
  flow: FlowDefinition
  steps?: EngineStep[]
}
