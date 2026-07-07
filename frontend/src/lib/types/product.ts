export interface Product {
  id: number;
  title: string;
  price: string;
  sale_price: string;
  sale_title: string;
  url: string;
  style: string;
  color: string;
  season: string;
  material: string;
  fabric: string;
  safety_level: string;
  height: string;
  gender: string;
  main_images: string;
  sku_images: string;
  oss_image_urls: string;
  bg_image_url: string;
  source: string;
  status: string;
  crawled_at: string | null;
  created_at: string;
  listed_note_platforms?: string[];
  listed_note_shop_account_ids?: Record<string, number[]>;
}

export interface ProductListResponse {
  total: number;
  items: Product[];
}

export interface ProductQueryParams {
  page?: number;
  page_size?: number;
  search?: string;
  source?: string;
  status?: string;
  listed_only?: boolean;
  has_platform_id?: boolean;
  note_listable_only?: boolean;
}
