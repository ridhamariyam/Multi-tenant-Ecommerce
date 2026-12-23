import type { Metadata } from 'next';
import { notFound } from 'next/navigation';

import PreviewFrame from '@/components/ecommee/preview/PreviewFrame';
import { NO_INDEX } from '@/lib/seo';
import { getStorefront } from '@/lib/storefront/brand';
import { PRESETS } from '@/lib/storefront/themeFallback';
import type { ThemeTemplate } from '@/types/theme';

export const metadata: Metadata = { title: 'Store preview', robots: NO_INDEX };

/**
 * The Try Basic page's preview frame: the visitor's store on Basic's template, drawn from their form.
 * With ?template=<key>: the sample shop on that template, for choosing one (Super admin and client links).
 */
export default async function StorePreviewPage({ searchParams }: { searchParams: Promise<{ template?: string }> }) {
  if ((await getStorefront()).status === 'unknown') notFound();
  const { template } = await searchParams;
  if (template === undefined) return <PreviewFrame />;
  if (!Object.hasOwn(PRESETS, template)) notFound();
  return <PreviewFrame template={template as ThemeTemplate} />;
}
