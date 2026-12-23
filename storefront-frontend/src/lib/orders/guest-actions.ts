'use server';

import { cookies } from 'next/headers';

import { guestCartApi } from '@/lib/api/cart';
import { apiRequest } from '@/lib/api/client';
import { ApiError, ApiUnreachableError } from '@/lib/api/errors';
import { guestCheckoutApi, type GuestAddressInput, type GuestContactInput } from '@/lib/api/orders';
import { getActionAccessToken } from '@/lib/auth/session';
import { clearGuestCart, readGuestCart } from '@/lib/cart/guest-cart';
import type { CheckoutPreview, Order, OrderTracking, PaymentMethod, RazorpayVerification } from '@/types/orders';

/**
 * Guest checkout.
 *
 * The storefront keeps a guest's cart in its own cookie, while the backend
 * prices and orders a guest cart of its own (named by a cart token). Each
 * call here first makes the backend cart match the cookie, so the price the
 * guest sees and the order they place are for exactly what is in their bag.
 */

const CART_TOKEN_COOKIE = 'cliq_guest_cart_token';
const CART_TOKEN_MAX_AGE_SECONDS = 7 * 24 * 60 * 60;

export interface GuestCheckoutInput {
  contact: GuestContactInput;
  address: GuestAddressInput;
  couponCode: string | null;
  idempotencyKey: string;
  paymentMethod: PaymentMethod;
}

export type GuestPreviewResult = { preview: CheckoutPreview | null; error: string | null };

export type GuestPlaceResult =
  | { status: 'placed'; order: Order }
  | { status: 'error'; message: string; fieldErrors: Record<string, string> };

class EmptyCartError extends Error {}

function message(error: unknown): string {
  if (error instanceof EmptyCartError) return 'Your bag is empty -- add something before checking out.';
  if (error instanceof ApiError) {
    if (error.isRateLimited) return 'Too many attempts. Please wait a minute and try again.';
    return error.message;
  }
  if (error instanceof ApiUnreachableError) return 'Could not reach the store. Try again in a moment.';
  throw error;
}

/** Same lines and quantities, in any order. */
function sameLines(a: { variant_id: string; quantity: number }[], b: { variant_id: string; quantity: number }[]) {
  if (a.length !== b.length) return false;
  const wanted = new Map(a.map(line => [line.variant_id, line.quantity]));
  return b.every(line => wanted.get(line.variant_id) === line.quantity);
}

async function syncedCartToken(): Promise<string> {
  const lines = await readGuestCart();
  if (lines.length === 0) throw new EmptyCartError();

  const store = await cookies();
  let token = store.get(CART_TOKEN_COOKIE)?.value ?? null;

  // A token can be spent (its order placed), expired, or never issued.
  let current = token ? await guestCartApi.get(token).catch(() => null) : null;
  if (!token || !current) {
    const created = await guestCartApi.create();
    if (!created.guest_token) throw new ApiUnreachableError();
    token = created.guest_token;
    current = created;
    store.set(CART_TOKEN_COOKIE, token, {
      httpOnly: true,
      sameSite: 'lax',
      secure: process.env.NODE_ENV === 'production',
      path: '/',
      maxAge: CART_TOKEN_MAX_AGE_SECONDS,
    });
  }

  if (!sameLines(lines, current.items)) {
    if (current.items.length > 0) await guestCartApi.clear(token);
    for (const line of lines) await guestCartApi.addItem(token, line.variant_id, line.quantity);
  }

  return token;
}

/** Price the guest's bag; an address (or just a pincode) adds delivery, GST and the COD fee. */
export async function previewGuestCheckout(input: {
  address?: GuestAddressInput | null;
  pincode?: string | null;
  couponCode?: string | null;
  paymentMethod?: PaymentMethod;
}): Promise<GuestPreviewResult> {
  try {
    const token = await syncedCartToken();
    const preview = await guestCheckoutApi.preview(token, input);
    return { preview, error: null };
  } catch (error) {
    return { preview: null, error: message(error) };
  }
}

/**
 * Pro stores: keep the shopper's name and phone/email on their cart, so the
 * merchant's abandoned-cart list can reach them by WhatsApp if they leave.
 * The API ignores it on other plans. Never fails the checkout.
 */
export async function saveCartContact(contact: { name: string; phone: string; email: string; whatsapp_opt_in?: boolean }): Promise<void> {
  try {
    const token = await syncedCartToken();
    await apiRequest('/storefront/cart/contact', {
      method: 'PUT',
      body: { name: contact.name || null, phone: contact.phone || null, email: contact.email || null, whatsapp_opt_in: contact.whatsapp_opt_in ?? null },
      headers: { 'X-Cart-Token': token },
      cache: 'no-store',
    });
  } catch {
    // Nothing to tell the shopper: this is for the merchant only.
  }
}

export async function placeGuestOrder(input: GuestCheckoutInput): Promise<GuestPlaceResult> {
  // Someone who signed in on another tab checks out from their account instead.
  if (await getActionAccessToken()) {
    return { status: 'error', message: 'You are signed in -- reload the page to check out from your account.', fieldErrors: {} };
  }

  try {
    const token = await syncedCartToken();
    const order = await guestCheckoutApi.placeOrder(token, input);

    // The backend cart is spent; empty the bag the shopper sees too.
    await clearGuestCart();
    (await cookies()).delete(CART_TOKEN_COOKIE);

    return { status: 'placed', order };
  } catch (error) {
    const fieldErrors = error instanceof ApiError ? error.fieldErrors() : {};
    return { status: 'error', message: message(error), fieldErrors };
  }
}

export type WhatsAppRequestResult =
  | { status: 'saved'; requestNumber: string; message: string; whatsappUrl: string; total: string }
  | { status: 'error'; message: string; fieldErrors: Record<string, string> };

/**
 * "Send order on WhatsApp" (stores with WhatsApp order requests): the backend prices the bag,
 * saves it with a WA- number and writes the message. The same key returns the same request,
 * so a double click never makes two. The bag is kept: nothing is ordered until the store
 * has the money.
 */
export async function sendWhatsAppOrderRequest(input: {
  contact: GuestContactInput;
  address: GuestAddressInput;
  idempotencyKey: string;
}): Promise<WhatsAppRequestResult> {
  try {
    const token = await syncedCartToken();
    const saved = await apiRequest<{ request_number: string; message: string; whatsapp_url: string; total_amount: string }>(
      '/checkout/whatsapp-request',
      {
        method: 'POST',
        body: { contact: input.contact, address: input.address },
        headers: { 'X-Cart-Token': token, 'Idempotency-Key': input.idempotencyKey },
        cache: 'no-store',
      },
    );
    return {
      status: 'saved',
      requestNumber: saved.request_number,
      message: saved.message,
      whatsappUrl: saved.whatsapp_url,
      total: saved.total_amount,
    };
  } catch (error) {
    const fieldErrors = error instanceof ApiError ? error.fieldErrors() : {};
    return { status: 'error', message: message(error), fieldErrors };
  }
}

export type TrackResult = { tracking: OrderTracking | null; error: string | null };

/** Public order tracking: the order number plus the phone it was placed with. */
export async function trackOrder(orderNumber: string, phone: string): Promise<TrackResult> {
  const number = orderNumber.trim();
  const digits = phone.trim();
  if (!number || !digits) return { tracking: null, error: 'Enter your order number and phone number.' };

  try {
    return { tracking: await guestCheckoutApi.track(number, digits), error: null };
  } catch (error) {
    if (error instanceof ApiError && (error.isNotFound || error.status === 422)) {
      return { tracking: null, error: 'No order matches that order number and phone number.' };
    }
    return { tracking: null, error: message(error) };
  }
}

/** Confirm a guest's Razorpay payment. The order stays placed either way. */
export async function confirmGuestPayment(verification: RazorpayVerification): Promise<{ ok: boolean; message: string | null }> {
  try {
    await guestCheckoutApi.verifyPayment(verification);
    return { ok: true, message: null };
  } catch (error) {
    return { ok: false, message: message(error) };
  }
}
