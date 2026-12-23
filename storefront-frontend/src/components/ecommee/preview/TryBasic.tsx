'use client';

import { type ChangeEvent, useCallback, useEffect, useRef, useState } from 'react';

import type { PublicPlan } from '@/lib/api/plans';
import type { PlatformHome } from '@/lib/storefront/brand';

import styles from '../Ecommee.module.css';
import { rupees, SALES_PHONE_LABEL, SALES_TEL, SALES_WHATSAPP } from '../contact';
import { startAction } from '../start';
import {
  BASIC_PRODUCT_LIMIT,
  type PreviewBanner,
  type PreviewMessage,
  type PreviewProduct,
  type PreviewStore,
  PREVIEW_BANNERS,
  PREVIEW_PRODUCTS,
  SAMPLE_STORE,
} from './model';

const DESKTOP_WIDTH = 1280;
const PHONE_WIDTH = 390;
const FRAME_HEIGHT = 900;

type Device = 'desktop' | 'phone';

/** A picked file as a URL only this browser can open: nothing is uploaded. */
function pick(event: ChangeEvent<HTMLInputElement>): string | null {
  const file = event.target.files?.[0];
  event.target.value = '';
  return file && file.type.startsWith('image/') ? URL.createObjectURL(file) : null;
}

let nextId = 100;

/** The shapes the Basic template shows pictures in. */
const SHAPES = {
  logo: { best: 'A wide PNG with a clear background, about 600 × 200 px.', w: 3, h: 1 },
  banner: {
    best: 'Wide, at least 1920 × 800 px. Phones show the middle part, so keep faces and words in the centre.',
    w: 1920,
    h: 800,
  },
  product: { best: 'Portrait 3:4, at least 1200 × 1600 px, on a plain background.', w: 3, h: 4 },
} as const;
type Shape = keyof typeof SHAPES;

/** What to tell the visitor about a picked picture, once its real size is known. */
function checkPicture(url: string, shape: Shape): Promise<string | null> {
  return new Promise(resolve => {
    const img = new Image();
    img.onload = () => {
      const { naturalWidth: w, naturalHeight: h } = img;
      const ratio = w / h;
      const size = `${w} × ${h} px`;
      if (shape === 'banner') {
        if (ratio < 1.6) return resolve(`This picture is ${size}, not wide enough: the top and bottom will be cut off. Best: 1920 × 800 px.`);
        if (w < 1600) return resolve(`This picture is ${size}: it may look blurry on a computer. Use one at least 1920 px wide.`);
      }
      if (shape === 'product') {
        if (ratio > 0.9) return resolve(`This photo is ${size}: products show as a 3:4 portrait, so the sides will be cut off. Best: 1200 × 1600 px.`);
        if (w < 800) return resolve(`This photo is ${size}: it may look blurry. Use one at least 1200 px wide.`);
      }
      if (shape === 'logo' && ratio < 1) return resolve(`This logo is ${size}: a tall logo shows small in the header. A wide one fits best.`);
      resolve(null);
    };
    img.onerror = () => resolve('We could not read this picture. Try a JPG or PNG.');
    img.src = url;
  });
}

/** The right shape for a picture, drawn to scale, with the size in words. */
function SizeHint({ shape }: Readonly<{ shape: Shape }>) {
  const { best, w, h } = SHAPES[shape];
  const long = 44;
  const width = w >= h ? long : (long * w) / h;
  const height = w >= h ? (long * h) / w : long;
  return (
    <p className={styles.trySize}>
      <span aria-hidden="true" className={styles.tryShape} style={{ width, height }} />
      <span>{best}</span>
    </p>
  );
}

export default function TryBasic({ home, basic }: Readonly<{ home: PlatformHome; basic: PublicPlan | null }>) {
  const [store, setStore] = useState<PreviewStore>(SAMPLE_STORE);
  const [device, setDevice] = useState<Device>('desktop');
  const [notes, setNotes] = useState<Record<string, string | null>>({});
  const preview = useRef<HTMLElement>(null);
  const [previewVisible, setPreviewVisible] = useState(true);

  /** Use a picked picture and say if its size will look wrong in the store. */
  const takePicture = (key: string, shape: Shape, url: string | null, apply: (url: string) => void) => {
    if (!url) return;
    apply(url);
    setNotes(n => ({ ...n, [key]: null }));
    void checkPicture(url, shape).then(note => setNotes(n => ({ ...n, [key]: note })));
  };

  // On a phone the preview sits under the form: start it in phone view and offer a jump to it.
  useEffect(() => {
    if (window.matchMedia('(max-width: 900px)').matches) setDevice('phone');
    const element = preview.current;
    if (!element) return;
    const observer = new IntersectionObserver(([entry]) => setPreviewVisible(entry.isIntersecting), { threshold: 0.15 });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const frame = useRef<HTMLIFrameElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [stageWidth, setStageWidth] = useState(0);

  const send = useCallback(() => {
    const message: PreviewMessage = { type: 'ecommee-preview', store };
    frame.current?.contentWindow?.postMessage(message, window.location.origin);
  }, [store]);

  // Every change goes straight to the preview; the frame also asks once it has loaded.
  useEffect(send, [send]);
  useEffect(() => {
    const ready = (event: MessageEvent<PreviewMessage>) => {
      if (event.origin === window.location.origin && event.data?.type === 'ecommee-preview-ready') send();
    };
    window.addEventListener('message', ready);
    return () => window.removeEventListener('message', ready);
  }, [send]);

  // The desktop preview is a real 1280px page, scaled to fit the stage.
  useEffect(() => {
    const element = stage.current;
    if (!element) return;
    const fit = () => setStageWidth(element.clientWidth);
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const set = <K extends keyof PreviewStore>(key: K, value: PreviewStore[K]) => setStore(s => ({ ...s, [key]: value }));
  const setBanner = (i: number, patch: Partial<PreviewBanner>) =>
    setStore(s => ({ ...s, banners: s.banners.map((b, j) => (j === i ? { ...b, ...patch } : b)) }));
  const setProduct = (id: string, patch: Partial<PreviewProduct>) =>
    setStore(s => ({ ...s, products: s.products.map(p => (p.id === id ? { ...p, ...patch } : p)) }));

  const width = device === 'desktop' ? DESKTOP_WIDTH : PHONE_WIDTH;
  const scale = stageWidth ? Math.min(1, stageWidth / width) : 0;
  const left = Math.max(0, (stageWidth - width * scale) / 2);
  const buy = startAction(home.signupUrl, 'Start with Basic', { plan: 'Basic', store: store.name.trim() });
  const price = basic ? rupees(basic.monthly_price) : null;
  const setup = basic && basic.setup_fee > 0 ? rupees(basic.setup_fee) : null;

  return (
    <div className={styles.try}>
      <header className={styles.tryIntro}>
        <p className={styles.kickerDark}>Try the Basic plan</p>
        <h1>See your own store before you buy</h1>
        <p>
          Type your store&apos;s details and watch it appear in our free Default design, exactly as your shoppers
          would see it. Nothing is saved or uploaded: your pictures stay on this device.
        </p>
      </header>

      <div className={styles.tryGrid}>
        <form className={styles.tryForm} onSubmit={e => e.preventDefault()} aria-label="Your store">
          <fieldset>
            <legend>Your brand</legend>
            <label>
              Store name
              <input value={store.name} maxLength={60} onChange={e => set('name', e.target.value)} />
            </label>
            <label>
              Tagline
              <input value={store.tagline} maxLength={140} onChange={e => set('tagline', e.target.value)} />
            </label>
            <div className={styles.tryRow}>
              <label>
                Main colour
                <input type="color" value={store.primary} onChange={e => set('primary', e.target.value)} />
              </label>
              <label>
                Second colour
                <input type="color" value={store.secondary} onChange={e => set('secondary', e.target.value)} />
              </label>
            </div>
            <label>
              Logo (optional)
              <input type="file" accept="image/*" onChange={e => takePicture('logo', 'logo', pick(e), url => set('logo', url))} />
            </label>
            <SizeHint shape="logo" />
            {notes.logo && (
              <p className={styles.tryNote} role="status">
                {notes.logo}
              </p>
            )}
            {store.logo && (
              <button type="button" className={styles.tryLink} onClick={() => set('logo', null)}>
                Use my store name instead of a logo
              </button>
            )}
          </fieldset>

          <fieldset>
            <legend>Announcement bar</legend>
            <label>
              Messages (separate them with |)
              <input value={store.announcement} maxLength={200} onChange={e => set('announcement', e.target.value)} />
            </label>
          </fieldset>

          <fieldset>
            <legend>Homepage banners</legend>
            <SizeHint shape="banner" />
            {store.banners.map((banner, i) => (
              <div key={i} className={styles.tryItem}>
                <div className={styles.tryItemHead}>
                  <strong>Banner {i + 1}</strong>
                  <button
                    type="button"
                    className={styles.tryLink}
                    onClick={() => setStore(s => ({ ...s, banners: s.banners.filter((_, j) => j !== i) }))}>
                    Remove
                  </button>
                </div>
                <label>
                  Picture
                  <input
                    type="file"
                    accept="image/*"
                    onChange={e => takePicture(`banner-${i}`, 'banner', pick(e), url => setBanner(i, { image: url }))}
                  />
                </label>
                {notes[`banner-${i}`] && (
                  <p className={styles.tryNote} role="status">
                    {notes[`banner-${i}`]}
                  </p>
                )}
                <label>
                  Heading
                  <input value={banner.heading} maxLength={80} onChange={e => setBanner(i, { heading: e.target.value })} />
                </label>
                <label>
                  Text
                  <input value={banner.text} maxLength={140} onChange={e => setBanner(i, { text: e.target.value })} />
                </label>
                <label>
                  Button
                  <input value={banner.cta} maxLength={30} onChange={e => setBanner(i, { cta: e.target.value })} />
                </label>
              </div>
            ))}
            {store.banners.length < PREVIEW_BANNERS && (
              <label className={styles.tryAdd}>
                + Add a banner picture
                <input
                  type="file"
                  accept="image/*"
                  onChange={e =>
                    takePicture(`banner-${store.banners.length}`, 'banner', pick(e), image =>
                      set('banners', [...store.banners, { image, heading: '', text: '', cta: 'Shop Now' }]),
                    )
                  }
                />
              </label>
            )}
          </fieldset>

          <fieldset>
            <legend>Products</legend>
            <p className={styles.tryHint}>
              The preview shows up to {PREVIEW_PRODUCTS}. A Basic store holds up to {BASIC_PRODUCT_LIMIT} products, each
              with its own sizes, stock and pictures. Categories become your store&apos;s menu.
            </p>
            <SizeHint shape="product" />
            {store.products.map(product => (
              <div key={product.id} className={styles.tryItem}>
                <div className={styles.tryProduct}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- the visitor's own picture */}
                  {product.image ? <img src={product.image} alt="" /> : <span aria-hidden="true">+</span>}
                  <label className={styles.tryPhoto}>
                    {product.image ? 'Change photo' : 'Add photo'}
                    <input
                      type="file"
                      accept="image/*"
                      onChange={e =>
                        takePicture(`product-${product.id}`, 'product', pick(e), url => setProduct(product.id, { image: url }))
                      }
                    />
                  </label>
                  <button
                    type="button"
                    className={styles.tryLink}
                    onClick={() => setStore(s => ({ ...s, products: s.products.filter(p => p.id !== product.id) }))}>
                    Remove
                  </button>
                </div>
                {notes[`product-${product.id}`] && (
                  <p className={styles.tryNote} role="status">
                    {notes[`product-${product.id}`]}
                  </p>
                )}
                <label>
                  Name
                  <input value={product.name} maxLength={80} onChange={e => setProduct(product.id, { name: e.target.value })} />
                </label>
                <div className={styles.tryRow}>
                  <label>
                    Price (₹)
                    <input
                      inputMode="decimal"
                      value={product.price}
                      onChange={e => setProduct(product.id, { price: e.target.value.replace(/[^0-9.]/g, '') })}
                    />
                  </label>
                  <label>
                    Category
                    <input value={product.category} maxLength={40} onChange={e => setProduct(product.id, { category: e.target.value })} />
                  </label>
                </div>
                <label className={styles.tryCheck}>
                  <input type="checkbox" checked={product.featured} onChange={e => setProduct(product.id, { featured: e.target.checked })} />
                  Show in Top Picks
                </label>
              </div>
            ))}
            {store.products.length < PREVIEW_PRODUCTS && (
              <button
                type="button"
                className={styles.tryAddButton}
                onClick={() =>
                  set('products', [
                    ...store.products,
                    { id: `p${nextId++}`, name: 'New product', price: '999', category: 'New In', image: '', featured: false },
                  ])
                }>
                + Add a product
              </button>
            )}
          </fieldset>

          <fieldset>
            <legend>Contact (shown in your footer)</legend>
            <div className={styles.tryRow}>
              <label>
                WhatsApp number
                <input inputMode="tel" value={store.whatsapp} onChange={e => set('whatsapp', e.target.value)} placeholder="9876543210" />
              </label>
              <label>
                Phone
                <input inputMode="tel" value={store.phone} onChange={e => set('phone', e.target.value)} />
              </label>
            </div>
            <label>
              Email
              <input type="email" value={store.email} onChange={e => set('email', e.target.value)} />
            </label>
            <label>
              Address
              <input value={store.address} onChange={e => set('address', e.target.value)} />
            </label>
            <label>
              Instagram link
              <input value={store.instagram} onChange={e => set('instagram', e.target.value)} placeholder="https://instagram.com/yourbrand" />
            </label>
          </fieldset>

          <button type="button" className={styles.tryLink} onClick={() => setStore(SAMPLE_STORE)}>
            Start again with the sample
          </button>
        </form>

        <section ref={preview} id="try-preview" className={styles.tryPreview} aria-label="Preview of your store">
          <div className={styles.tryToolbar}>
            <div role="group" aria-label="Preview size" className={styles.tryDevices}>
              <button type="button" aria-pressed={device === 'desktop'} onClick={() => setDevice('desktop')}>
                Desktop
              </button>
              <button type="button" aria-pressed={device === 'phone'} onClick={() => setDevice('phone')}>
                Phone
              </button>
            </div>
            <span className={styles.tryUrl}>
              {(store.name.trim() || 'yourbrand').toLowerCase().replace(/[^a-z0-9]+/g, '')}.ecommee.online
            </span>
          </div>
          <div ref={stage} className={styles.tryStage} style={{ height: FRAME_HEIGHT * scale }}>
            <iframe
              ref={frame}
              title="Your store on the Basic plan"
              src="/store-preview"
              onLoad={send}
              style={{ width, height: FRAME_HEIGHT, left, transform: `scale(${scale})`, visibility: scale ? 'visible' : 'hidden' }}
            />
          </div>

          <div className={styles.tryBuy}>
            <div>
              <strong>Like it? Get this store on Basic.</strong>
              <p>
                {price ? `${price} a month` : 'Basic'}
                {setup ? `, plus ${setup} one-time setup` : ''}. Message us and we&apos;ll send you a private link to add
                your products and pay. Your first month starts the day your store goes live.
              </p>
            </div>
            <a {...buy.link} className={styles.cta}>
              {buy.label}
            </a>
          </div>
          <p className={styles.tryOther}>
            Questions before you buy? Call{' '}
            <a href={SALES_TEL}>{SALES_PHONE_LABEL}</a> or{' '}
            <a href={SALES_WHATSAPP} target="_blank" rel="noreferrer">
              message us on WhatsApp
            </a>
            .
          </p>
        </section>
      </div>

      {!previewVisible && (
        <a href="#try-preview" className={styles.tryJump}>
          See your store
        </a>
      )}
    </div>
  );
}
