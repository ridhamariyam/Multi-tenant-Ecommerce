import path from "node:path";
import type { NextConfig } from "next";

/* Who may show the store in a frame: the store itself and the merchant console (its Store design
   page previews the store live). CONSOLE_ORIGIN is the console's address, e.g. https://app.ecommee.online. */
const CONSOLE_ORIGINS = [
  process.env.CONSOLE_ORIGIN,
  process.env.RAILWAY_SERVICE_CONSOLE_URL && `https://${process.env.RAILWAY_SERVICE_CONSOLE_URL}`,
  process.env.NODE_ENV !== 'production' && 'http://localhost:3001',
].filter(Boolean);

const SECURITY_HEADERS = [
  { key: 'Strict-Transport-Security', value: 'max-age=31536000; includeSubDomains' },
  { key: 'X-Content-Type-Options', value: 'nosniff' },
  { key: 'Content-Security-Policy', value: `frame-ancestors 'self' ${CONSOLE_ORIGINS.join(' ')}`.trim() },
  { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
  { key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=()' },
];

/* Hosts product images may come from: the API (uploads served at /media) and,
   with S3 storage, the bucket's public URL. Both are read at build time. */
function imageHost(url: string | undefined) {
  if (!url) return [];
  try {
    const { protocol, hostname, port } = new URL(url);
    return [{ protocol: protocol.replace(':', '') as 'http' | 'https', hostname, ...(port ? { port } : {}) }];
  } catch {
    return [];
  }
}

const nextConfig: NextConfig = {
  poweredByHeader: false,
  /* A self-contained server (node server.js) for the Docker image. */
  output: 'standalone',
  /* Trace server files from this app, not a stray lockfile higher up the disk. */
  outputFileTracingRoot: path.join(__dirname),
  /* Browser API calls go through the storefront's own domain, so the API
     sees which brand's store they come from (the proxy sets X-Forwarded-Host). */
  async rewrites() {
    const api = (process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || '').replace(/\/+$/, '');
    return api ? [{ source: '/api/v1/:path*', destination: `${api}/:path*` }] : [];
  },
  async redirects() {
    /* Shop entry points that have no page of their own. */
    return [
      ...['/shop', '/bestseller', '/bestsellers', '/best-sellers'].map(source => ({
        source,
        destination: '/products',
        permanent: false,
      })),
      /* The home page is /. */
      { source: '/home', destination: '/', permanent: false },
      /* Duplicate template pages, removed: each URL lands on the one real page. */
      ...[
        ['/cart-items', '/cart'],
        ['/shop-cart', '/cart'],
        ['/check-out', '/checkout'],
        ['/my-account', '/account'],
        ['/my-orders', '/account/orders'],
        ['/payment-history', '/account/orders'],
        ['/order-details/:id*', '/account/orders'],
        ['/order-success/:id*', '/account/orders'],
        ['/invoice/:id*', '/account/orders'],
        ['/shop-wishlist', '/wishlist'],
        ['/shop-list', '/products'],
        ['/single-product/:id', '/products/:id'],
        ['/login', '/signin'],
        ['/signup', '/signin'],
        ['/registration', '/signin'],
        ['/otp-verification', '/signin'],
      ].map(([source, destination]) => ({ source, destination, permanent: true })),
    ];
  },
  async headers() {
    return [
      { source: '/:path*', headers: SECURITY_HEADERS },
      {
        source: '/signin',
        headers: [
          {
            key: 'Cross-Origin-Opener-Policy',
            value: 'same-origin-allow-popups',
          },
        ],
      },
    ];
  },
  images: {
    /* Product images are served by the API host or the media bucket; the seed data by picsum. */
    remotePatterns: [
      ...imageHost(process.env.NEXT_PUBLIC_API_URL),
      ...imageHost(process.env.NEXT_PUBLIC_MEDIA_URL),
      // Demo catalogue images (seed data).
      { protocol: "https", hostname: "picsum.photos" },
      { protocol: "https", hostname: "fastly.picsum.photos" },
    ],
  },
};

export default nextConfig;
