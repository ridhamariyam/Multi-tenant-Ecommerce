import { apiRequest } from '@/lib/api/client';
import { CUSTOM_FALLBACK } from '@/components/ecommee/plans';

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

/** Custom's starting prices ("from"): Custom is quoted per client, so it is not on the price list. */
export type CustomStart = Pick<PublicPlan, 'monthly_price' | 'setup_fee'> & {
  /** Small, Medium and Large, once they are on sale; empty before that. */
  sizes?: CustomSize[];
};

/** Prices in paise. */
export interface CustomSize {
  key: string;
  name: string;
  /** "from": the build price is where it starts. */
  starts_from: boolean;
  build: number;
  plan_monthly: number;
  plan_yearly: number;
  software_monthly: number;
  software_yearly: number;
}

/** Something bought beside a plan: once, or every month or year. */
export interface AddOn {
  key: string;
  name: string;
  text: string;
  once?: number;
  monthly?: number;
  yearly?: number;
}

interface SiteOffers {
  custom: CustomSize[];
  addons: AddOn[];
  /** Announced for Pro as "Launching soon": "whatsapp_api", "assistant". */
  soon: string[];
}
const NONE: SiteOffers = { custom: [], addons: [], soon: [] };

/** Custom sizes and add-ons, as far as they are on sale (empty when the API can't say). */
export async function siteOffers(): Promise<SiteOffers> {
  try {
    const got = await apiRequest<Partial<SiteOffers>>('/plans/offers', { revalidate: 300, tags: ['plans'] });
    return { ...NONE, ...got };
  } catch {
    return NONE;
  }
}

export async function customPlan(): Promise<CustomStart> {
  const { custom: sizes } = await siteOffers();
  try {
    const plan = await apiRequest<PublicPlan>('/plans/custom', { revalidate: 300, tags: ['plans'] });
    return { monthly_price: plan.monthly_price, setup_fee: plan.setup_fee, sizes };
  } catch {
    return { ...CUSTOM_FALLBACK, sizes };
  }
}
