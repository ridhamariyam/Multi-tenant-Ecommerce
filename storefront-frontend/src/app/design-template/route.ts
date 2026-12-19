import { NextResponse } from 'next/server';

import { getBrand } from '@/lib/storefront/brand';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';
import { sizeDemo } from '@/lib/storefront/sizeDemo';

/**
 * This store's original Classic design from code (src/clients/), as JSON: where the console's
 * Store design editor starts, and what "Reset to the original design" goes back to. It is the
 * same content the public store shows before any design is saved, so it is public too.
 */
export async function GET() {
  const brand = await getBrand();
  const template = brand && !brand.platformHome && brand.slug !== DEMO_STORE_SLUG && brand.themeDocument.template === 'classic'
    ? sizeDemo(brand)
    : null;
  return NextResponse.json(
    { template },
    { status: template ? 200 : 404, headers: { 'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-store' } },
  );
}
