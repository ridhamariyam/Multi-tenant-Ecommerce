/** What a store's plan switches on for shoppers (from GET /storefront/resolve). Safe in client components. */

export interface StorefrontFeatures {
  /** "Order on WhatsApp" on product pages, to this number. */
  whatsappOrderButton: boolean;
  whatsappNumber: string | null;
  /** A small "Powered by Ecommee" in the footer (Basic). */
  poweredByFooter: boolean;
  /** The coupon field at checkout. */
  coupons: boolean;
  /** Checkout saves the shopper's contact on the cart (Pro: abandoned carts). */
  abandonedCartList: boolean;
  /** "Send order on WhatsApp" at checkout saves a WA- request the store confirms once paid. */
  whatsappOrderRequests: boolean;
  /** Ordering on WhatsApp at all (platform switch): off hides every WhatsApp order button, fallbacks included. */
  whatsappOrdering: boolean;
  /** The store sends offer emails, so checkout may ask shoppers to opt in. */
  marketingEmails: boolean;
  /** Photos shown per product; null = all. */
  photoLimit: number | null;
  /** Pro with IDs filled in: Meta Pixel / Google Analytics. Null otherwise. */
  ads: { metaPixelId: string | null; gaMeasurementId: string | null } | null;
}

/** Before the API sends `features`: everything new stays off, and coupons keep showing as they did. */
export const NO_FEATURES: StorefrontFeatures = {
  whatsappOrderButton: false,
  whatsappNumber: null,
  poweredByFooter: false,
  coupons: true,
  abandonedCartList: false,
  whatsappOrderRequests: false,
  whatsappOrdering: false,
  marketingEmails: false,
  photoLimit: null,
  ads: null,
};
