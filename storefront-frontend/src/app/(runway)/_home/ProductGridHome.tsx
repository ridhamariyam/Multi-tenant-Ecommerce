import Link from 'next/link';

import CollectionCard from '@/app/(storefront)/(shop)/collections/_components/CollectionCard';
import collectionStyles from '@/app/(storefront)/(shop)/collections/_components/Collection.module.css';
import homeStyles from '@/app/(storefront)/(home)/home/_components/luxe/Home.module.css';
import layoutStyles from '@/app/(storefront)/StorefrontLayout.module.css';
import StorefrontShell from '@/components/StorefrontShell';
import LuxeFooter from '@/components/luxe/LuxeFooter';
import LuxeHeader from '@/components/luxe/LuxeHeader';
import MobileBottomNav from '@/components/luxe/MobileBottomNav';
import type { UserProfile } from '@/types/auth';
import type { Cart, Wishlist } from '@/types/cart';
import type { ProductSummaryStorefront } from '@/types/catalogue';

import styles from './ProductGridHome.module.css';

/**
 * The home page of a brand with no lookbook to show yet: its featured (or
 * newest) products in the normal storefront shell. Never the platform's
 * built-in demo looks, which pin another store's sample products.
 */
export default function ProductGridHome({
  storeName,
  description,
  products,
  user,
  cart,
  wishlist,
}: {
  storeName: string;
  description: string | null;
  products: ProductSummaryStorefront[];
  user: UserProfile | null;
  cart: Cart;
  wishlist: Wishlist;
}) {
  return (
    <StorefrontShell user={user} cart={cart} wishlist={wishlist}>
      <div className={`page-wraper ${homeStyles.page} ${layoutStyles.shell}`}>
        <LuxeHeader />
        <main className={layoutStyles.content}>
          <section className={`${homeStyles.container} ${collectionStyles.intro} ${styles.intro}`}>
            <h1 className={collectionStyles.title}>{storeName}</h1>
            {description && <p className={collectionStyles.description}>{description}</p>}
          </section>
          <section className={`${homeStyles.container} ${collectionStyles.listing}`} aria-label="Products">
            {products.length === 0 ? (
              <div className={collectionStyles.empty}>
                <p>New products are on their way. Check back soon.</p>
              </div>
            ) : (
              <>
                <div className={collectionStyles.grid} data-testid="home-product-grid">
                  {products.map((product, index) => (
                    <CollectionCard key={product.id} product={product} colors={[]} priority={index < 4} />
                  ))}
                </div>
                <div className={styles.more}>
                  <Link href="/products" className={collectionStyles.outlineButton}>
                    Shop all products
                  </Link>
                </div>
              </>
            )}
          </section>
          <MobileBottomNav />
        </main>
        <LuxeFooter />
      </div>
    </StorefrontShell>
  );
}
