import type { Metadata } from 'next';

import { NO_INDEX } from '@/lib/seo';
import { viewCashOrder } from '@/lib/whatsapp/actions';

import styles from '../Info.module.css';
import ConfirmOrder from './ConfirmOrder';

export const metadata: Metadata = { title: 'Confirm your order', robots: NO_INDEX };

/** From the button in a cash on delivery message. Opening it confirms nothing: the shopper has to press Confirm. */
export default async function ConfirmOrderPage({ searchParams }: { searchParams: Promise<{ t?: string }> }) {
  const { t } = await searchParams;
  const { order, error } = t ? await viewCashOrder(t) : { order: null, error: 'This link is incomplete. Open it again from the message.' };
  return (
    <div className={styles.page}>
      <div className={styles.wrap}>
        <p className={styles.kicker}>Cash on delivery</p>
        <h1 className={styles.title}>Confirm your order</h1>
        {t && order ? <ConfirmOrder token={t} initial={order} /> : <p role="alert">{error}</p>}
      </div>
    </div>
  );
}
