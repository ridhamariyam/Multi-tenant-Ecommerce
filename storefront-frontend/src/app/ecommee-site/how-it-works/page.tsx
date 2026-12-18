import Link from 'next/link';

import { freeLabel, rupees } from '@/components/ecommee/contact';
import { siteLinks } from '@/components/ecommee/site/data';
import { Parcel } from '@/components/ecommee/site/Illustrations';
import { pageMeta } from '@/components/ecommee/site/meta';
import { FinalCta, PageHead } from '@/components/ecommee/site/Parts';
import s from '@/components/ecommee/site/site.module.css';
import { listPlans, type PublicPlan } from '@/lib/api/plans';

export const metadata = pageMeta({
  title: 'How it works: live in about 8 days | Ecommee',
  description:
    'How Ecommee builds your store: see the demo, pay the setup fee, we build in 7 days, you review it and go live within 24 hours. Costs and payment terms.',
  path: '/how-it-works',
  card: 'how-it-works',
});

const STEPS = [
  { title: 'See the demo', text: 'We show you a working demo store and the dashboard you will use, so you know exactly what you are getting.' },
  { title: 'Choose a plan and pay the setup fee', text: '₹500 for Basic, ₹1,500 for Pro, or half of the build for Custom.', meta: 'Setup fee' },
  { title: 'Send us your material', text: 'Your logo, brand colours, product photos, product names, prices, sizes and business details. You can also add products yourself.' },
  { title: 'We build your store', text: 'We match the design to your brand and improve weak product photos.', meta: '7 days on Basic, 10 days on Pro' },
  { title: 'Review your store', text: 'On the last setup day you see the complete working store and your dashboard.' },
  { title: 'Ask for changes', text: 'One free round of changes on Basic, two on Pro and Custom. More changes are quoted before we make them.' },
  { title: 'Pay the first month', text: '₹699 for Basic, ₹1,499 for Pro. You pay only after you have seen your store.', meta: 'First month' },
  { title: 'Go live within 24 hours', text: 'Your store opens with cash on delivery and WhatsApp ordering, ready to share on Instagram and WhatsApp.' },
  { title: 'Turn on online payments', text: 'We connect your own Razorpay account for you, so UPI, card and net banking payments go straight to your bank. Ask from your dashboard when you are ready.' },
  { title: 'Run your store', text: 'You add products and handle orders. Every plan gets priority support on WhatsApp, and you can upgrade any time.' },
];

/** Prices from the API (the yearly offer changes them on 1 January); the plans document's numbers as fallback. */
function costs(plans: PublicPlan[]) {
  const plan = (code: string) => plans.find(p => p.code === code);
  const basic = plan('BASIC');
  const pro = plan('PRO');
  const money = (p: PublicPlan | undefined, key: 'setup_fee' | 'monthly_price' | 'yearly_price', fallback: string) =>
    p ? rupees(p[key]) : fallback;
  const free = basic ? freeLabel(basic) : '';
  return [
    { item: 'Setup fee', amount: `${money(basic, 'setup_fee', '₹500')} Basic, ${money(pro, 'setup_fee', '₹1,500')} Pro, from ₹14,999 Custom`, when: 'Before setup starts. Not refundable.' },
    { item: 'First month', amount: `${money(basic, 'monthly_price', '₹699')} Basic, ${money(pro, 'monthly_price', '₹1,499')} Pro, from ₹1,999 Custom`, when: 'After you review your store, before it goes live.' },
    { item: 'Monthly plan', amount: 'Same as the first month', when: 'Every month, in advance.' },
    { item: `Yearly plan (instead of monthly${free ? `, ${free}` : ''})`, amount: `${money(basic, 'yearly_price', '₹6,990')} Basic, ${money(pro, 'yearly_price', '₹14,990')} Pro`, when: 'Once a year, in advance.' },
    { item: 'Changes after your free revisions', amount: 'Quoted per request', when: 'Before the change is made.' },
    { item: 'Your own domain (Pro and Custom)', amount: 'The domain’s own yearly cost', when: 'Paid by you; we set it up.' },
    { item: 'Razorpay fees', amount: 'Razorpay’s own fee on each online payment', when: 'Taken by Razorpay.' },
    { item: 'Commission on your sales', amount: '₹0', when: 'Never.' },
  ];
}

export default async function HowItWorksPage() {
  const [{ demoUrl }, plans] = await Promise.all([siteLinks(), listPlans()]);
  return (
    <>
      <PageHead
        title="From first call to a live store in about 8 days"
        lead="About 8 days on Basic and 11 on Pro. You pay the setup fee to start, and the first month only after you have seen your complete store."
        path="/how-it-works"
        crumb="How it works"
      />

      <section className={s.section} aria-labelledby="steps" style={{ paddingTop: 40 }}>
        <div className={`${s.shell} ${s.grid2}`} style={{ alignItems: 'start' }}>
          <div>
            <h2 id="steps" className={s.h2} style={{ marginBottom: 28 }}>
              The 10 steps
            </h2>
            <ol className={s.steps}>
              {STEPS.map(step => (
                <li key={step.title} className={s.step}>
                  <h3>{step.title}</h3>
                  {step.meta && <p className={s.stepMeta}>{step.meta}</p>}
                  <p>{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
          <div style={{ position: 'sticky', top: 110 }}>
            <Parcel className={s.illus} />
          </div>
        </div>
      </section>

      <section className={`${s.section} ${s.sectionMist}`} aria-labelledby="costs">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 id="costs" className={s.h2}>
              What you pay, and when
            </h2>
            <p className={s.lead}>
              A one-time setup fee, then a monthly or yearly plan. Ecommee takes no commission on your sales.{' '}
              <Link href="/pricing" className={s.textLink}>
                See what each plan includes
              </Link>
            </p>
          </div>
          <div className={s.tableWrap}>
            <table className={s.table}>
              <caption className={s.srOnly}>Costs and payment terms</caption>
              <thead>
                <tr>
                  <th scope="col">What</th>
                  <th scope="col">How much</th>
                  <th scope="col">When</th>
                </tr>
              </thead>
              <tbody>
                {costs(plans).map(row => (
                  <tr key={row.item}>
                    <th scope="row">{row.item}</th>
                    <td>{row.amount}</td>
                    <td>{row.when}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className={s.prose} style={{ marginTop: 28 }}>
            <h3>If a monthly payment is missed</h3>
            <p>Your store is paused until it is paid. Nothing is deleted.</p>
            <h3>Custom projects</h3>
            <p>Half of the build is paid before work starts and half before the store goes live. We write down the scope first.</p>
            <p>
              <Link href="/refund-policy">Refund and cancellation policy</Link>
            </p>
          </div>
        </div>
      </section>

      <FinalCta demoUrl={demoUrl} />
    </>
  );
}
