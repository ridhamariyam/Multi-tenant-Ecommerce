import type { Metadata } from 'next';
import { notFound } from 'next/navigation';

import PreviewFrame from '@/components/ecommee/preview/PreviewFrame';
import { NO_INDEX } from '@/lib/seo';
import { getStorefront } from '@/lib/storefront/brand';

export const metadata: Metadata = { title: 'Store preview', robots: NO_INDEX };

/** The Try Basic page's preview frame: the visitor's store on Basic's template, drawn from their form. */
export default async function StorePreviewPage() {
  if ((await getStorefront()).status === 'unknown') notFound();
  return <PreviewFrame />;
}
