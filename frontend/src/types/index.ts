export interface User {
  id: string
  email: string
  display_name: string
  status: string
  roles: string[]
  last_login_at?: string
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface Source {
  id: string
  name: string
  source_type: string
  url_masked?: string
  refresh_interval: number
  enabled: boolean
  last_refresh_at?: string
  last_success_at?: string
  last_error_code?: string
  last_error_message?: string
  created_at?: string
}

export interface NodeItem {
  id: string
  name: string
  protocol: string
  server: string
  port: number
  tls_enabled: boolean
  sni?: string
  transport: string
  status: string
  enabled: boolean
  region?: string
  latency_ms?: number
  latency_status?: string
  last_checked_at?: string
  tags: string[]
  group_ids: string[]
  source_ids: string[]
}

export interface Group {
  id: string
  name: string
  description: string
  color: string
  sort_order: number
  node_count: number
}

export interface Panel {
  id: string
  name: string
  base_url: string
  auth_mode: string
  tls_verify: boolean
  timeout_seconds: number
  version?: string
  enabled: boolean
  readonly: boolean
  last_sync_at?: string
  last_error?: string
}

export interface Plan {
  id: string
  name: string
  description: string
  duration_days: number
  traffic_limit_bytes?: number
  speed_limit_mbps?: number
  device_limit?: number
  amount_minor: number
  currency: string
  status: string
}

export interface Order {
  id: string
  order_no: string
  user_id: string
  plan_id?: string
  amount_minor: number
  currency: string
  status: string
  provider?: string
  provider_trade_no?: string
  paid_at?: string
  created_at?: string
}

export interface RefreshRun {
  id: string
  status: string
  http_status?: number
  started_at?: string
  finished_at?: string
  error_code?: string
  error_message?: string
  parsed_count: number
  failed_count: number
  created_count: number
  updated_count: number
  content_summary?: string
}

export interface PanelClientItem {
  id: string
  panel_id: string
  inbound_id?: string
  remote_client_id: string
  email?: string
  user_id?: string
  enabled: boolean
  expiry_at?: string
  total_bytes: number
  last_seen_up: number
  last_seen_down: number
  counter_epoch: number
  last_synced_at?: string
}
