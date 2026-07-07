import { api } from "./client";
import type { AppConfig } from "@/lib/types/app-config";

export const getAppConfig = () => api.get<AppConfig>("/app-config");
