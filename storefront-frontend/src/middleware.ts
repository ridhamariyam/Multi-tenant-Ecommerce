import { NextResponse, type NextRequest } from 'next/server';

import { authApi } from '@/lib/api/auth';
import { STORE_PREVIEW_COOKIE, forwardedClientIp, shopperHost } from '@/lib/api/visited-host';
import {
  ACCESS_TOKEN_COOKIE,
  REFRESH_MAX_AGE_SECONDS,
  REFRESH_TOKEN_COOKIE,
  accessCookieOptions,
  isTokenExpired,
  sessionCookieOptions,
} from '@/lib/auth/cookies';
import { SIGN_IN_PARAM } from '@/lib/auth/sign-in-url';
import { MESSAGE_LINK, isMarketingHost, keepsStorePath, retiredStoreRedirect, SITE_FILES, SITE_PAGES, SITE_PREFIX, siteRedirect } from '@/lib/ecommee-site';
import { DESIGN_PREVIEW_COOKIE, DESIGN_PREVIEW_HEADER, DESIGN_PREVIEW_PARAM } from '@/lib/storefront/design-preview';

/**
 * Routes that need a signed-in customer.
 *
 * /cart and /checkout are deliberately absent: guests keep a cookie-backed
 * cart (merged after sign-in) and can check out without an account.
 */
const CUSTOMER_PREFIXES = ['/account', '/order-confirmation'];

function matches(pathname: string, prefixes: string[]): boolean {
  return prefixes.some(prefix => pathname === prefix || pathname.startsWith(`${prefix}/`));
}

/**
 * Refresh the session and guard protected routes.
 *
 * Refresh has to happen here because Next forbids writing cookies while
 * rendering: a server component can read the access token but cannot
 * replace an expired one. Middleware runs before rendering and can set
 * cookies on the response, so it is the only place a rotation can be
 * persisted -- and because the matcher below covers server action posts as
 * well as navigations, every path into the app passes through it.
 *
 * Guarding here is a first gate, not the authority. Every protected call
 * is checked again by the backend against the role on the token, so a
 * bypass of this check still fails at the API.
 */
export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  /* ecommee.online is the Ecommee website (app/ecommee-site); a store's domain
     never takes this branch, and the root files below pass through untouched. */
  const retired = retiredStoreRedirect(shopperHost(request.headers));
  if (retired) return NextResponse.redirect(`${retired}${pathname === '/' ? '' : pathname}`, 301);
  const site = ecommeeSite(request);
  if (site) return site;

  /* Local development through a tunnel only: Next's /api/v1 proxy forwards the
     Host header (localhost:3000), so pass the tunnel's public address on as the
     host instead, or the API would not know which brand's store the call is for. */
  if (pathname.startsWith('/api/v1')) {
    const forwarded = request.headers.get('x-forwarded-host')?.split(',')[0]?.trim();
    if (process.env.NODE_ENV === 'production' || !forwarded) return NextResponse.next();
    const headers = new Headers(request.headers);
    headers.set('host', forwarded);
    return NextResponse.next({ request: { headers } });
  }

  /* The private review link (?preview=<token>) from the Ecommee team: keep the
     token in a cookie and drop it from the address, so every page of the
     unpublished store opens for this visitor while they review it. */
  const preview = request.nextUrl.searchParams.get('preview');
  if (preview && /^[A-Za-z0-9._-]{10,400}$/.test(preview)) {
    const clean = request.nextUrl.clone();
    clean.searchParams.delete('preview');
    const response = NextResponse.redirect(clean);
    response.cookies.set(STORE_PREVIEW_COOKIE, preview, {
      httpOnly: true,
      sameSite: 'lax',
      secure: process.env.NODE_ENV === 'production',
      path: '/',
      maxAge: 30 * 24 * 60 * 60,
    });
    return response;
  }

  /* The console's live preview of an unpublished design: the link's token, kept in a cookie so
     the draft still shows after clicking around inside the preview. The API checks the token. */
  const previewFromLink = request.nextUrl.searchParams.get(DESIGN_PREVIEW_PARAM);
  const designPreview = previewFromLink ?? request.cookies.get(DESIGN_PREVIEW_COOKIE)?.value ?? null;

  let accessToken = request.cookies.get(ACCESS_TOKEN_COOKIE)?.value ?? null;
  const refreshToken = request.cookies.get(REFRESH_TOKEN_COOKIE)?.value ?? null;

  let refreshed: { access: string; refresh: string } | null = null;
  let refreshFailed = false;

  /* Rotation is driven by the token's own `exp`, not by whether a cookie is
     still around. The two used to be the same test, and they disagree: the
     cookie's lifetime is counted from the browser's clock when the response
     arrives, `exp` from the API's when the token was signed. In the window
     between them the cookie was sent, so nothing rotated, and every call the
     page made came back 401 -- a signed-in customer rendered as a guest,
     with /account bouncing them to sign-in. */
  if (isTokenExpired(accessToken) && refreshToken) {
    try {
      const tokens = await authApi.refresh(refreshToken, {
        host: shopperHost(request.headers),
        ip: forwardedClientIp(request.headers.get('x-forwarded-for')),
      });
      accessToken = tokens.access_token;
      refreshed = { access: tokens.access_token, refresh: tokens.refresh_token };
    } catch {
      accessToken = null;
      refreshFailed = true;
    }
  } else if (isTokenExpired(accessToken)) {
    accessToken = null;
  }

  let response: NextResponse;

  if (matches(pathname, CUSTOMER_PREFIXES) && !accessToken) {
    const url = request.nextUrl.clone();
    url.pathname = '/';
    url.search = `?${SIGN_IN_PARAM}=1&next=${encodeURIComponent(pathname + search)}`;
    response = NextResponse.redirect(url);
  } else if (refreshed) {
    /* The rotated token has to reach the render, not just the browser: a
       server component reads the cookies that came in with the request, and
       those still carry the expired one. */
    const headers = new Headers(request.headers);
    const jar = request.cookies;
    jar.set(ACCESS_TOKEN_COOKIE, refreshed.access);
    jar.set(REFRESH_TOKEN_COOKIE, refreshed.refresh);
    headers.set('cookie', jar.toString());
    if (designPreview) headers.set(DESIGN_PREVIEW_HEADER, designPreview);
    else headers.delete(DESIGN_PREVIEW_HEADER); // only the middleware sets it
    response = NextResponse.next({ request: { headers } });
  } else {
    const headers = new Headers(request.headers);
    if (designPreview) headers.set(DESIGN_PREVIEW_HEADER, designPreview);
    else headers.delete(DESIGN_PREVIEW_HEADER); // only the middleware sets it
    response = NextResponse.next({ request: { headers } });
  }

  if (previewFromLink) {
    const production = process.env.NODE_ENV === 'production';
    response.cookies.set(DESIGN_PREVIEW_COOKIE, previewFromLink, {
      httpOnly: true,
      path: '/',
      maxAge: 2 * 60 * 60,
      // Framed by the console on another host: cross-site in production (custom domains).
      sameSite: production ? 'none' : 'lax',
      secure: production,
    });
  }

  if (refreshed) {
    response.cookies.set(ACCESS_TOKEN_COOKIE, refreshed.access, accessCookieOptions());
    response.cookies.set(
      REFRESH_TOKEN_COOKIE,
      refreshed.refresh,
      sessionCookieOptions(REFRESH_MAX_AGE_SECONDS),
    );
  }

  if (refreshFailed) {
    response.cookies.delete(ACCESS_TOKEN_COOKIE);
    response.cookies.delete(REFRESH_TOKEN_COOKIE);
  }

  return response;
}

/** The Ecommee website's routing, on its own domain only. Null: carry on as a store. */
function ecommeeSite(request: NextRequest): NextResponse | null {
  const { pathname } = request.nextUrl;
  if (!isMarketingHost(shopperHost(request.headers))) {
    // A store's domain: its own root files as before, and no way into the website's pages.
    if (pathname in SITE_FILES) return NextResponse.next();
    if (pathname === SITE_PREFIX || pathname.startsWith(`${SITE_PREFIX}/`)) {
      const url = request.nextUrl.clone();
      url.pathname = `/_missing${pathname}`;
      return NextResponse.rewrite(url);
    }
    return null;
  }
  const url = request.nextUrl.clone();
  if (pathname === SITE_PREFIX || pathname.startsWith(`${SITE_PREFIX}/`)) {
    // One address per page: the clean one.
    url.pathname = pathname.slice(SITE_PREFIX.length) || '/';
    return NextResponse.redirect(url, 308);
  }
  if (pathname in SITE_FILES) {
    url.pathname = SITE_FILES[pathname];
    return NextResponse.rewrite(url);
  }
  if (SITE_PAGES.has(pathname) || MESSAGE_LINK.test(pathname) || pathname.startsWith('/og/')) {
    url.pathname = pathname === '/' ? SITE_PREFIX : `${SITE_PREFIX}${pathname}`;
    return NextResponse.rewrite(url);
  }
  const target = siteRedirect(pathname);
  if (target) {
    const [path, hash] = target.split('#');
    url.pathname = path;
    url.search = '';
    url.hash = hash ? `#${hash}` : '';
    return NextResponse.redirect(url, 301);
  }
  if (keepsStorePath(pathname)) return null;
  // Anything else is the website's 404, not a store page.
  url.pathname = `${SITE_PREFIX}${pathname}`;
  return NextResponse.rewrite(url);
}

export const config = {
  matcher: [
    /*
     * Everything except Next's own assets and files with an extension, so
     * the refresh runs on navigations rather than on every image request.
     */
    '/((?!_next/static|_next/image|favicon.ico|assets|.*\\.).*)',
    /* The Ecommee website's root files (ecommee.online only; stores pass straight through). */
    '/sitemap.xml',
    '/robots.txt',
    '/manifest.webmanifest',
    '/icon.svg',
    '/favicon.ico',
    '/apple-touch-icon.png',
  ],
};
