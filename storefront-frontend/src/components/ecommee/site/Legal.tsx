import type { ReactNode } from 'react';

import { PageHead } from './Parts';
import { LEGAL_LAST_UPDATED, legalEntity, TEAM_EMAIL, WHATSAPP_LABEL } from './site';
import s from './site.module.css';

/** A legal page: heading, who "we" are, the text, and how to reach us. */
export function LegalPage({ title, path, crumb, children }: Readonly<{ title: string; path: string; crumb: string; children: ReactNode }>) {
  const { name, address } = legalEntity();
  const runBy = [name, address].filter(Boolean).join(', ');
  return (
    <>
      <PageHead title={title} path={path} crumb={crumb} lead={`Last updated ${LEGAL_LAST_UPDATED}.`} />
      <section className={s.section} style={{ paddingTop: 28 }}>
        <div className={`${s.shell} ${s.prose}`}>
          <p>
            Ecommee (ecommee.online){runBy ? ` is run by ${runBy}` : ''} (“Ecommee”, “we”, “us”).
          </p>
          {children}
          <h2>Contact us</h2>
          <p>
            Email <a href={`mailto:${TEAM_EMAIL}`}>{TEAM_EMAIL}</a> or WhatsApp {WHATSAPP_LABEL}.
            {address ? ` Postal address: ${address}.` : ''}
          </p>
        </div>
      </section>
    </>
  );
}
