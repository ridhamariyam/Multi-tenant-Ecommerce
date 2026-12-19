import path from "node:path";
import type { NextConfig } from "next";

/* Who may show the store in a frame: the store itself and the merchant console (its Store design
   page previews the store live). CONSOLE_ORIGIN is the console's address, e.g. https://app.ecommee.online;
   without it, the console is taken to be app.<the site's domain> (NEXT_PUBLIC_SITE_URL). Read at build
   time: the Dockerfile passes both in as build arguments. */
function consoleOrigins(env: Record<string, string | undefined> = process.env): string[] {
  const origins = new Set<string>();
  const add = (value: string | undefined) => {
    if (!value) return;
    try {
      const url = new URL(value.includes('://') ? value : `https://${value}`);
      const hostOk = /^[a-z0-9-]+(\.[a-z0-9-]+)*$/.test(url.hostname);
      if (hostOk && (url.protocol === 'https:' || url.protocol === 'http:')) origins.add(url.origin);
    } catch {
      /* not an address: ignored */
    }
  };
  for (const value of (env.CONSOLE_ORIGIN || '').split(/[\s,]+/)) add(value);
  add(env.RAILWAY_SERVICE_CONSOLE_URL);
  if (!env.CONSOLE_ORIGIN && env.NEXT_PUBLIC_SITE_URL) {
    try {
      const site = new URL(env.NEXT_PUBLIC_SITE_URL);
      if (site.protocol === 'https:' && site.hostname.includes('.')) add(`https://app.${site.hostname.replace(/^www\./, '')}`);
    } catch {
      /* no site address */
    }
  }
  if (env.NODE_ENV !== 'production') origins.add('http://localhost:3001');
  return [...origins];
}

const CONSOLE_ORIGINS = consoleOrigins();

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
