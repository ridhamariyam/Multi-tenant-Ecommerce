import { request } from "./client";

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

export const listAbandonedCarts = () => request<AbandonedCart[]>("/admin/abandoned-carts");
export const getProductFeed = () => request<ProductFeed>("/brand/product-feed");
