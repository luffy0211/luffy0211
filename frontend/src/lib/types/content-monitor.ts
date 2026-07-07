export interface ContentStats {
  total_views: number;
  total_interactions: number;
  avg_engagement_rate: number;
  hot_count: number;
  total_published: number;
  new_this_week: number;
}

export interface ContentSnapshot {
  views: number;
  likes: number;
  comments: number;
  collects: number;
  shares: number;
  engagement_rate: number;
}

export interface ContentItem {
  id: number;
  product_id: number;
  product_title: string;
  platform: string;
  platform_label: string;
  title: string;
  body: string;
  tags: string;
  status: string;
  scheduled_at: string | null;
  published_at: string | null;
  platform_content_id: string;
  error_msg: string;
  snapshot: ContentSnapshot | null;
}

export interface HotContent {
  content_id: number;
  product_id: number;
  platform: string;
  title: string;
  views: number;
  engagement_rate: number;
  likes: number;
  comments: number;
}

export interface HotContentResponse {
  items: HotContent[];
  total: number;
}

export interface ContentListResponse {
  items: ContentItem[];
  total: number;
}

export interface ContentTrendsResponse {
  trends: Record<string, Record<string, { views: number; likes: number; avg_engagement: number }>>;
  days: number;
}
