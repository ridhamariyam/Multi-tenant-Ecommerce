'use server';

import { apiRequest } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';

export interface CashOrder {
  order_number: string;
  total: string;
  state: 'open' | 'confirmed' | 'cancelled' | 'sent';
}

export type CashOrderResult = { order: CashOrder; error: null } | { order: null; error: string };

async function ask(action: 'view' | 'confirm', token: string): Promise<CashOrderResult> {
  try {
    const order = await apiRequest<CashOrder>(`/storefront/whatsapp/cod/${action}`, { method: 'POST', body: { token }, cache: 'no-store' });
    return { order, error: null };
  } catch (error) {
    if (error instanceof ApiError && error.status === 422) return { order: null, error: 'This link is not valid.' };
    return { order: null, error: error instanceof ApiError ? error.message : 'Could not reach the store. Try again.' };
  }
}

export async function viewCashOrder(token: string): Promise<CashOrderResult> {
  return ask('view', token);
}

export async function confirmCashOrder(token: string): Promise<CashOrderResult> {
  return ask('confirm', token);
}
