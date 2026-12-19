/* eslint-disable @next/next/no-img-element -- a static SVG logo; next/image adds nothing here */

/**
 * Shown on a domain no published store answers at (unknown, unpublished or suspended).
 * Ecommee's own navy and gold, because the address has no store whose branding could be used.
 * The HTTP status is 404: app/(storefront)/layout.tsx calls notFound() for these hosts.
 */
export default function StoreUnavailable() {
  return (
    <main
      style={{
        minHeight: '100dvh',
        display: 'grid',
        placeItems: 'center',
        padding: '24px 16px',
        fontFamily: 'Inter, Helvetica, Arial, sans-serif',
        textAlign: 'center',
        color: '#0e1433',
        background: 'linear-gradient(180deg, #f3f5fb 0%, #ffffff 60%)',
      }}
    >
      <div style={{ maxWidth: 460, width: '100%' }}>
        <a href="https://ecommee.online" aria-label="Ecommee home" style={{ display: 'inline-block', marginBottom: 28 }}>
          <img src="/ecommee/brand/logo.svg" alt="Ecommee" width={148} height={36} style={{ height: 36, width: 'auto' }} />
        </a>
        <p style={{ margin: '0 0 8px', fontSize: 13, fontWeight: 600, letterSpacing: '0.12em', color: '#7a5c14' }}>
          404 · STORE NOT FOUND
        </p>
        <h1 style={{ fontSize: 28, lineHeight: 1.25, margin: '0 0 12px', color: '#001462' }}>
          This store isn&apos;t available
        </h1>
        <p style={{ margin: '0 0 28px', lineHeight: 1.6, color: '#464e72' }}>
          There is no open store at this address. Check the spelling of the link. If you own this store, make sure it
          is published and the domain is connected in your Ecommee dashboard.
        </p>
        <a
          href="https://ecommee.online"
          style={{
            display: 'inline-block',
            padding: '12px 22px',
            borderRadius: 999,
            background: '#001462',
            color: '#fff',
            fontWeight: 600,
            textDecoration: 'none',
            boxShadow: 'inset 0 -2px 0 #c9a043',
          }}
        >
          Go to Ecommee
        </a>
      </div>
    </main>
  );
}
