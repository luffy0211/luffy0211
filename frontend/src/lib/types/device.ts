export interface Device {
  agent_id: string;
  machine_name: string;
  bound: boolean;
  bound_at: string | null;
  created_at: string;
}

export interface AgentStatus {
  connected: boolean;
  count: number;
  agent_ids: string[];
}
