import { api } from "./client";
import type { AgentStatus, Device } from "@/lib/types";

export const listDevices = () => api.get<Device[]>("/devices");
export const getAgentStatus = () => api.get<AgentStatus>("/agent/status");
export const claimDevice = (code: string) =>
  api.post<{ agent_id: string; machine_name: string }>("/devices/claim", { code });
export const deleteDevice = (agent_id: string) =>
  api.del<unknown>(`/devices/${agent_id}`);
