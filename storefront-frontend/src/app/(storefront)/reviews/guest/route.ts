import { revalidateTag } from 'next/cache';
import { NextResponse, type NextRequest } from 'next/server';

import { reviewApi } from '@/lib/api/reviews';
import { ApiError, ApiUnreachableError } from '@/lib/api/errors';
import { MAX_GUEST_REVIEW_IMAGES } from '@/types/reviews';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const ACCEPTED_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);
/** Mirrors the backend's `max_upload_bytes`; the backend enforces it regardless. */
const MAX_BYTES = 5 * 1024 * 1024;

function fail(status: number, message: string) {
  return NextResponse.json({ message }, { status });
}

/**
 * A review without an account: name, email, phone, stars, words and 1 to 3 photos, sent in one request
 * (photos can't go through a server action: its body is capped below a phone photo) and passed
 * to the backend's `POST /reviews/guest`. The backend is the authority on every check
 * (product, sizes, that each file really is an image, a per-shopper limit); these only fail fast.
 */
export async function POST(request: NextRequest) {
  const origin = request.headers.get('origin');
  const host = request.headers.get('x-forwarded-host') ?? request.headers.get('host');
  let sameOrigin = false;
  try {
    sameOrigin = !!origin && !!host && new URL(origin).host === host;
  } catch {
    sameOrigin = false;
  }
  if (!sameOrigin) return fail(403, 'Invalid request origin.');

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return fail(400, 'Your review could not be read. Try again.');
  }

  const productId = String(form.get('product_id') ?? '');
  const rating = Number(form.get('rating'));
  const name = String(form.get('name') ?? '').trim();
  const email = String(form.get('email') ?? '').trim();
  const phone = String(form.get('phone') ?? '').trim();
  const title = String(form.get('title') ?? '').trim();
  const comment = String(form.get('comment') ?? '').trim();
  if (!UUID.test(productId)) return fail(404, 'That product is not available to review.');
  if (!Number.isInteger(rating) || rating < 1 || rating > 5) return fail(400, 'Please select a star rating.');
  if (!name) return fail(400, 'Enter your name.');
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return fail(400, 'Enter a valid email address.');
  if (phone.replace(/\D/g, '').length < 10) return fail(400, 'Enter a valid phone number.');

  const photos = form.getAll('photos').filter((f): f is File => f instanceof File && f.size > 0);
  if (!photos.length) return fail(400, 'Add at least one photo.');
  if (photos.length > MAX_GUEST_REVIEW_IMAGES) return fail(400, `Add at most ${MAX_GUEST_REVIEW_IMAGES} photos.`);
  for (const photo of photos) {
    if (!ACCEPTED_TYPES.has(photo.type)) return fail(415, 'Photos must be JPEG, PNG or WebP.');
    if (photo.size > MAX_BYTES) return fail(413, 'Each photo must be 5 MB or smaller.');
  }

  const body = new FormData();
  body.set('product_id', productId);
  body.set('rating', String(rating));
  body.set('name', name.slice(0, 80));
  body.set('email', email.slice(0, 255));
  body.set('phone', phone.slice(0, 20));
  if (title) body.set('title', title.slice(0, 150));
  if (comment) body.set('comment', comment.slice(0, 2000));
  photos.forEach(photo => body.append('photos', photo, photo.name || 'photo'));

  try {
    const review = await reviewApi.createGuest(body);
    revalidateTag(`reviews:${productId}`);
    return NextResponse.json({ review }, { status: 201 });
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 429) return fail(429, 'You have sent a few reviews already. Please try again later.');
      return fail(error.status, error.message);
    }
    if (error instanceof ApiUnreachableError) return fail(502, 'Could not reach the store. Try again in a moment.');
    throw error;
  }
}
