import { request } from "./client";

export interface AdsTracking {
  meta_pixel_id: string | null;
  ga_measurement_id: string | null;
}

export interface AbandonedCart {
  id: string;
  name: string | null;
  phone: string | null;
  email: string | null;
  items: { name: string; quantity: number }[];
  item_count: number;
  value: string;
  last_activity_at: string;
  whatsapp_url: string | null;
}

export interface ProductFeed {
  ready: boolean;
  feed_url: string | null;
  domain: string | null;
  reason: string | null;
}

export const getAdsTracking = () => request<AdsTracking>("/brand/ads-tracking");
export const saveAdsTracking = (body: AdsTracking) => request<AdsTracking>("/brand/ads-tracking", { method: "PUT", body });
export const listAbandonedCarts = () => request<AbandonedCart[]>("/admin/abandoned-carts");
export const getProductFeed = () => request<ProductFeed>("/brand/product-feed");
