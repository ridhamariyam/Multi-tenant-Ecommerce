import { siteLinks } from '@/components/ecommee/site/data';
import EnquiryForm from '@/components/ecommee/site/EnquiryForm';
import { Icon, WhatsAppIcon } from '@/components/ecommee/site/icons';
import { pageMeta } from '@/components/ecommee/site/meta';
import { PageHead } from '@/components/ecommee/site/Parts';
import { TEAM_EMAIL, WHATSAPP_LABEL, whatsappLink } from '@/components/ecommee/site/site';
import s from '@/components/ecommee/site/site.module.css';

export const metadata = pageMeta({
  title: 'Contact Ecommee on WhatsApp or email',
  description: 'Talk to the Ecommee team about an online store for your business: WhatsApp +91 90372 06737, email, or send us a short enquiry and we will message you.',
  path: '/contact',
  card: 'contact',
});

export default async function ContactPage() {
  const { demoUrl } = await siteLinks();
  return (
    <>
      <PageHead
        title="Talk to us"
        lead="The quickest way is WhatsApp. Or leave your details below and we’ll message you, in Malayalam or English."
        path="/contact"
        crumb="Contact"
      />
      <section className={s.section} style={{ paddingTop: 40 }} aria-labelledby="enquiry">
        <div className={`${s.shell} ${s.grid2}`} style={{ alignItems: 'start', gap: 48 }}>
          <div>
            <h2 id="enquiry" className={s.h2} style={{ fontSize: 28, marginBottom: 20 }}>
              Send an enquiry
            </h2>
            <EnquiryForm />
          </div>
          <div style={{ display: 'grid', gap: 16 }}>
            <a href={whatsappLink()} className={s.card} target="_blank" rel="noopener" style={{ textDecoration: 'none', display: 'grid', gap: 6 }}>
              <span className={s.glyph} style={{ background: '#167a42' }} aria-hidden="true">
                <WhatsAppIcon />
              </span>
              <h3>WhatsApp</h3>
              <p>{WHATSAPP_LABEL}</p>
            </a>
            <a href={`mailto:${TEAM_EMAIL}`} className={s.card} style={{ textDecoration: 'none', display: 'grid', gap: 6 }}>
              <span className={s.glyph} aria-hidden="true">
                <Icon name="receipt" />
              </span>
              <h3>Email</h3>
              <p>{TEAM_EMAIL}</p>
            </a>
            <a href={demoUrl} className={s.card} style={{ textDecoration: 'none', display: 'grid', gap: 6 }}>
              <span className={s.glyph} aria-hidden="true">
                <Icon name="eye" />
              </span>
              <h3>See the demo store</h3>
              <p>Look around a working store first.</p>
            </a>
            <div className={s.card} style={{ display: 'grid', gap: 6 }}>
              <span className={s.glyph} aria-hidden="true">
                <Icon name="pin" />
              </span>
              <h3>Where we are</h3>
              <p>Kerala, India. We work with businesses across India.</p>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
