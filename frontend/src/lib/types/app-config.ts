export interface AppConfigTenant {
  id: number;
  name: string;
  slug: string;
  status: string;
  plan: string;
  agent_channel: string;
}

export interface AppConfigMember {
  role: string;
}

export interface AppConfigBrand {
  name: string;
  logo_text: string;
}

export interface AppConfigPlatform {
  code: string;
  label: string;
  category: string;
  enabled: boolean;
  visible: boolean;
  capabilities: string[];
}

export interface AppConfigNavItem {
  href: string;
  label: string;
  icon: string;
  feature?: string;
  soon?: boolean;
  admin_only?: boolean;
}

export interface AppConfigNavGroup {
  key: string;
  label: string;
  default_path: string;
  paths: string[];
  items: AppConfigNavItem[];
}

export interface AppConfig {
  version: number;
  tenant: AppConfigTenant;
  member: AppConfigMember;
  brand: AppConfigBrand;
  features: Record<string, boolean>;
  limits: Record<string, number | string | boolean>;
  platforms: AppConfigPlatform[];
  nav_groups: AppConfigNavGroup[];
}
