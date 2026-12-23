'use client';

import { useState } from 'react';

import styles from '../track-order/TrackOrder.module.css';

import { type CashOrder, confirmCashOrder } from '@/lib/whatsapp/actions';

const SAID: Record<Exclude<CashOrder['state'], 'open'>, string> = {
  confirmed: 'Thank you. Your order is confirmed and the shop will send it.',
  cancelled: 'This order was cancelled. Contact the shop if that is a mistake.',
  sent: 'This order is already on its way, so there is nothing to confirm.',
};

export default function ConfirmOrder({ token, initial }: { token: string; initial: CashOrder }) {
  const [order, setOrder] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setBusy(true);
    setError(null);
    const result = await confirmCashOrder(token);
    setBusy(false);
    if (result.order) setOrder(result.order);
    else setError(result.error);
  }

  return (
    <div>
      <p>
        Order <strong>{order.order_number}</strong>. You pay <strong>{order.total}</strong> when it arrives.
      </p>
      {order.state === 'open' ? (
        <button type="button" className={styles.button} disabled={busy} onClick={confirm}>
          {busy ? 'Saving…' : 'Yes, send my order'}
        </button>
      ) : (
        <p role="status">{SAID[order.state]}</p>
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
