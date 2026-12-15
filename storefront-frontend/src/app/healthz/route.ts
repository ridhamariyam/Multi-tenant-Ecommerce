// Liveness for the hosting platform's health check: no brand lookup, no API call.
// Also says which commit is deployed (Railway sets RAILWAY_GIT_COMMIT_SHA on
// GitHub deploys; `railway up` uploads have none, so "unknown").
export const dynamic = 'force-dynamic';

export function GET() {
  const commit = (process.env.GIT_COMMIT_SHA || process.env.RAILWAY_GIT_COMMIT_SHA || '').trim().slice(0, 40) || 'unknown';
  return new Response(`ok\ncommit ${commit}\n`, {
    headers: { 'content-type': 'text/plain', 'cache-control': 'no-store' },
  });
}
