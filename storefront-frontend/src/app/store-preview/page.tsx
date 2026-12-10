import type { Metadata } from 'next';

import PreviewFrame from '@/components/ecommee/preview/PreviewFrame';
import { NO_INDEX } from '@/lib/seo';

export const metadata: Metadata = { title: 'Store preview', robots: NO_INDEX };

/** The Try Basic page's preview frame: the visitor's store on Basic's template, drawn from their form. */
export default function StorePreviewPage() {
  return <PreviewFrame />;
}
