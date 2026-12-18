import type { ReactNode } from 'react';

import { PageHead, Unsure } from './Parts';
import { LEGAL_ENTITY, TEAM_EMAIL, WHATSAPP_LABEL } from './site';
import s from './site.module.css';

/** A legal page: heading, who "we" are, the text, and how to reach us. */
export function LegalPage({ title, path, crumb, children }: Readonly<{ title: string; path: string; crumb: string; children: ReactNode }>) {
  return (
    <>
      <PageHead title={title} path={path} crumb={crumb} lead={`Last updated ${LEGAL_ENTITY.lastUpdated}.`} />
      <section className={s.section} style={{ paddingTop: 28 }}>
        <div className={`${s.shell} ${s.prose}`}>
          <p>
            Ecommee (ecommee.online) is run by <Unsure>{LEGAL_ENTITY.name}</Unsure>, <Unsure>{LEGAL_ENTITY.address}</Unsure> (“Ecommee”, “we”,
            “us”).
          </p>
          {children}
          <h2>Contact us</h2>
          <p>
            Email <a href={`mailto:${TEAM_EMAIL}`}>{TEAM_EMAIL}</a> or WhatsApp {WHATSAPP_LABEL}. Postal address:{' '}
            <Unsure>{LEGAL_ENTITY.address}</Unsure>.
          </p>
        </div>
      </section>
    </>
  );
}
