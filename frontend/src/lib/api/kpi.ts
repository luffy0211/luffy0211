import { api } from "./client";
import type { KpiData } from "@/lib/types";

export const getKpi = () => api.get<KpiData>("/kpi");
