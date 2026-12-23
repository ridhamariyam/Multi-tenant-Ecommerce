import Link from 'next/link';

import { rupees, savingLabel } from '@/components/ecommee/contact';
import { siteLinks } from '@/components/ecommee/site/data';
import { Parcel } from '@/components/ecommee/site/Illustrations';
import { pageMeta } from '@/components/ecommee/site/meta';
import { FinalCta, PageHead } from '@/components/ecommee/site/Parts';
import s from '@/components/ecommee/site/site.module.css';
import { CUSTOM_FALLBACK, smallestCustom, startingPayment } from '@/components/ecommee/plans';
import { type AddOn, type CustomStart, customPlan, listPlans, type PublicPlan, siteOffers } from '@/lib/api/plans';

export const metadata = pageMeta({
  title: 'How it works: ready in 7 days | Ecommee',
  description:
    'How Ecommee builds your store: see the demo, pay the setup fee and first month, we build in 7 days, you review it and go live within 24 hours. Costs and payment terms.',
  path: '/how-it-works',
  card: 'how-it-works',
});

/** The steps, with the prices the API sells at (the plans document's numbers when it can't be reached). */
function steps(plans: PublicPlan[], custom: CustomStart) {
  const basic = plans.find(p => p.code === 'BASIC') ?? { setup_fee: 50000, monthly_price: 69900 };
  const pro = plans.find(p => p.code === 'PRO') ?? { setup_fee: 50000, monthly_price: 149900 };
  const start = (p: { setup_fee: number; monthly_price: number }) =>
    `${rupees(startingPayment(p))} (${rupees(p.setup_fee)} setup + ${rupees(p.monthly_price)} first month)`;
  const small = smallestCustom(custom);
  return [
    { title: 'See the demo', text: 'We show you a working demo store and the dashboard you will use, so you know exactly what you are getting.' },
    {
      title: 'Choose a plan and pay to start',
      text: `${start(basic)} for Basic, ${start(pro)} for Pro, or ${small ? `from ${rupees(small.build)} to build something Custom` : `${start(custom)} for Custom`}. The setup fee is not refundable.`,
      meta: 'Setup fee + first month',
    },
    { title: 'Send us your material', text: 'Your logo, brand colours, product photos, product names, prices, sizes and business details. You can also add products yourself.' },
    { title: 'We build your store', text: 'We match the design to your brand and improve weak product photos.', meta: '7 days on Basic and Pro' },
    { title: 'Review your store', text: 'On the last setup day you see the complete working store and your dashboard.' },
    { title: 'Ask for changes', text: 'One free round of changes on Basic, two on Pro and Custom. More changes are quoted before we make them.' },
    { title: 'Go live within 24 hours', text: 'Your store opens with cash on delivery, ready to share on Instagram and WhatsApp. Your first month starts that day.' },
    { title: 'Turn on online payments', text: 'We connect your own Razorpay account for you, so UPI, card and net banking payments go straight to your bank. Ask from your dashboard when you are ready.' },
    { title: 'Run your store', text: 'You add products and handle orders. Every plan gets priority support on WhatsApp, and you can upgrade any time.' },
    { title: 'Pay monthly or yearly', text: 'From the second month you pay in advance, every month or once a year. No commission on your sales.' },
  ];
}

/** Prices from the API; the plans document's numbers as fallback. */
function costs(plans: PublicPlan[], custom: CustomStart, addons: AddOn[]) {
  const templates = addons.filter(a => a.once !== undefined && a.key !== 'domain');
  const extra = addons.find(a => a.key === 'extra');
  const plan = (code: string) => plans.find(p => p.code === code);
  const basic = plan('BASIC');
  const pro = plan('PRO');
  const money = (p: PublicPlan | undefined, key: 'setup_fee' | 'monthly_price', fallback: string) =>
    p ? rupees(p[key]) : fallback;
  const yearly = (p: PublicPlan | undefined, name: string, price: string, saving: string) => {
    const saved = p ? savingLabel(p) : saving;
    return `${p ? rupees(p.yearly_price) : price} ${name}${saved ? ` (${saved.toLowerCase()})` : ''}`;
  };
  const small = smallestCustom(custom);
  return [
    { item: 'Setup fee', amount: `${money(basic, 'setup_fee', '₹500')} Basic, ${money(pro, 'setup_fee', '₹500')} Pro, from ${rupees(small ? small.build : custom.setup_fee)} Custom`, when: 'At sign-up, with the first month. Not refundable.' },
    { item: 'First month', amount: `${money(basic, 'monthly_price', '₹699')} Basic, ${money(pro, 'monthly_price', '₹1,499')} Pro, ${small ? `from ${rupees(small.plan_monthly)} more for Custom` : `from ${rupees(custom.monthly_price)} Custom`}`, when: 'At sign-up, with the setup fee. It starts the day your store goes live.' },
    { item: 'Monthly plan', amount: 'Same as the first month', when: 'Every month, in advance.' },
    { item: 'Yearly plan (instead of monthly)', amount: `${yearly(basic, 'Basic', '₹7,699', 'Save ₹689 a year')}, ${yearly(pro, 'Pro', '₹16,499', 'Save ₹1,489 a year')}`, when: 'Once a year, in advance.' },
    { item: 'Changes after your free revisions', amount: 'Quoted per request', when: 'Before the change is made.' },
    { item: 'Your own domain (optional)', amount: '₹499 once to connect it on Basic, free on Pro. Plus the domain’s own yearly cost', when: 'You buy and renew the domain yourself; we connect it.' },
    ...(templates.length
      ? [{ item: 'Another template (optional)', amount: templates.map(t => `${rupees(t.once ?? 0)} ${t.name.replace(/ template$/, '')}`).join(', '), when: 'Once. The Default design is free.' }]
      : []),
    ...(extra ? [{ item: 'An extra (optional)', amount: `${rupees(extra.monthly ?? 0)} a month or ${rupees(extra.yearly ?? 0)} a year each`, when: 'With your plan. Basic can have one, Pro any number.' }] : []),
    { item: 'Razorpay fees', amount: 'Razorpay’s own fee on each online payment', when: 'Taken by Razorpay.' },
    { item: 'Commission on your sales', amount: '₹0', when: 'Never.' },
  ];
}

export default async function HowItWorksPage() {
  const [{ demoUrl }, plans, custom, { addons }] = await Promise.all([siteLinks(), listPlans(), customPlan(), siteOffers()]);
  return (
    <>
      <PageHead
        title="Your store, ready in 7 days"
        lead="7 days on Basic and Pro. You pay the setup fee and your first month to start, and the month begins the day your store goes live."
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
              {steps(plans, custom ?? CUSTOM_FALLBACK).map(step => (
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
                {costs(plans, custom ?? CUSTOM_FALLBACK, addons).map(row => (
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
            <p>We remind you by email first. If it is still unpaid 7 days after the due date, your store is paused until you pay. Nothing is deleted.</p>
            <h3>Custom projects</h3>
            {smallestCustom(custom) ? (
              <p>We write down the scope and the price first. You pay part of the build before work starts and the rest before it goes live.</p>
            ) : (
              <p>The setup fee and the first month are paid before work starts. We write down the scope first.</p>
            )}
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
