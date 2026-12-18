import Link from 'next/link';

import s from '@/components/ecommee/site/site.module.css';

/** ecommee.online's 404, inside the website's header and footer. */
export default function EcommeeNotFound() {
  return (
    <section className={s.section}>
      <div className={s.shell}>
        <h1 className={s.pageH1}>We couldn’t find that page</h1>
        <p className={s.pageLead}>The address may be mistyped, or the page has moved.</p>
        <p style={{ marginTop: 24 }}>
          <Link href="/" className={s.textLink}>
            Go to the home page
          </Link>{' '}
          or{' '}
          <Link href="/pricing" className={s.textLink}>
            see our plans
          </Link>
          .
        </p>
      </div>
    </section>
  );
}
