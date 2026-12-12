import { apiRequest } from '@/lib/api/client';

/** One public plan, as `GET /plans` lists it (prices in paise). */
export interface PublicPlan {
  code: string;
  name: string;
  monthly_price: number;
  yearly_price: number;
  setup_fee: number;
  currency: string;
  product_limit: number | null;
  staff_limit: number | null;
  monthly_order_limit: number | null;
  monthly_message_quota: number;
  monthly_ai_images: number;
  features: Record<string, boolean>;
}

/** The plans on sale (Basic and Pro), cheapest first; empty when the API can't be reached. */
export async function listPlans(): Promise<PublicPlan[]> {
  try {
    const plans = await apiRequest<PublicPlan[]>('/plans', { revalidate: 300, tags: ['plans'] });
    return [...plans].sort((a, b) => a.monthly_price - b.monthly_price);
  } catch {
    return [];
  }
}
