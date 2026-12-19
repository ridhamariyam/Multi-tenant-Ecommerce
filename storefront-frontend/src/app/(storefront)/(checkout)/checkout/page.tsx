import { addressApi } from '@/lib/api/addresses';
import { checkoutApi, couponApi } from '@/lib/api/orders';
import { getAccessToken } from '@/lib/auth/session';
import { storeTemplate } from '@/clients/shared/storeTemplate';
import { getBrand, getStoreSite } from '@/lib/storefront/brand';
import type { CheckoutPromise } from '@/lib/storefront/sizeDemo';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';
import type { Address } from '@/types/addresses';
import type { Offer } from '@/types/orders';
import Checkout from './_components/Checkout';
import CheckoutAdsEvent from './_components/CheckoutAdsEvent';
import GuestCheckout from './_components/GuestCheckout';

/**
 * Price the cart and load saved addresses before the form renders.
 *
 * Signed-out shoppers get guest checkout (cash on delivery). For a signed-in
 * customer a failed call degrades to an empty address list and no preview
 * rather than crashing, and the form surfaces the real error on its next action.
 */
/**
 * A client store's own checkout promises: its dashboard's (Site settings), else its template's,
 * else only what holds for every shop. The demo keeps Classic's.
 */
async function shopPromises(): Promise<CheckoutPromise[] | undefined> {
  const brand = await getBrand();
  if (!brand || brand.slug === DEMO_STORE_SLUG) return undefined;
  const site = await getStoreSite();
  const promises = site.checkoutPromises ?? storeTemplate(brand).checkoutPromises ?? [
    { icon: 'shield', title: 'Secure payment', text: 'Paid through Razorpay; your card details never reach us' },
    { icon: 'support', title: 'Help with your order', text: 'See Contact for how to reach us' },
  ];
  // No promise about paying online while the store takes no online payment (orders go by WhatsApp then).
  return brand.onlinePayments ? promises : promises.filter(promise => promise.icon !== 'shield');
}

export default async function CheckoutPageRoute() {
  const token = await getAccessToken();
  const promises = await shopPromises();

  // Guests check out without an account (cash on delivery).
  if (!token) {
    const offers = await couponApi.listOffers().catch((): Offer[] => []);
    return (
      <>
        <CheckoutAdsEvent />
        <GuestCheckout availableOffers={offers} promises={promises} />
      </>
    );
  }

  const [addresses, preview, offers] = await Promise.all([
    addressApi.list(token).catch((): Address[] => []),
    checkoutApi.preview(token).catch(() => null),
    couponApi.listOffers().catch((): Offer[] => []),
  ]);

  return (
    <>
      <CheckoutAdsEvent />
      <Checkout initialAddresses={addresses} initialPreview={preview} availableOffers={offers} promises={promises} />
    </>
  );
}
