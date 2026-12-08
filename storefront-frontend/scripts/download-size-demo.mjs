#!/usr/bin/env node
/**
 * Downloads the size.co.uk homepage assets (captured 2026-12-09) used by the
 * Classic template's local demo (SIZE_DEMO=1, see src/lib/storefront/sizeDemo.ts).
 *
 *   node scripts/download-size-demo.mjs
 *
 * Files land in public/size-demo/, which is gitignored: they are size?'s own
 * images and are only for local reference while the template is customised.
 */
import { mkdir, stat, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'public', 'size-demo');
const CDN = 'https://www.size.co.uk/cdn/shop';
const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36';

/** [local file, remote path under /cdn/shop, width or null for the original] */
const ASSETS = [
  ['logo.png', '/files/size-new_logo.png', 400],
  ['hero-1.mp4', '/videos/c/vp/57930a0e446e479995a3cd7c990588c8/57930a0e446e479995a3cd7c990588c8.SD-480p-1.5Mbps-104329267.mp4', null],
  ['hero-1-poster.jpg', '/files/preview_images/57930a0e446e479995a3cd7c990588c8.thumbnail.0000000000.jpg', 1920],
  ['hero-1-mobile.jpg', '/files/Mob_Slim_Banner_750x850_14_1_39f0e816-619a-4e62-83c0-d7cba164818e.jpg', 750],
  ['card-him.jpg', '/files/1080x1350-categories-him.jpg', 600],
  ['card-her.jpg', '/files/1080x1350-categories-her.jpg', 600],
  ['card-men-fw.jpg', '/files/1080x1350-categories-men-fw.jpg', 600],
  ['card-women-fw.jpg', '/files/1080x1350-categories-women-fw.jpg', 600],
  ['card-clothing.jpg', '/files/1080x1350-categories-clothing.jpg', 600],
  ['card-accessory.jpg', '/files/1080x1350-categories-accessory.jpg', 600],
  ['card-under-20.jpg', '/files/1080x1350-categories-adi_bcb097ca-67b1-4a08-b367-d6f3408bd33f.jpg', 600],
  ['card-under-50.jpg', '/files/1080x1350-categories-adi_1_1.jpg', 600],
  ['card-under-100.jpg', '/files/1080x1350-categories-adi_2.jpg', 600],
  ['card-over-100.jpg', '/files/1080x1350-categories-adi_3.jpg', 600],
  ['banner-keen.jpg', '/files/Desktop_Banner_1920x492_5_2.jpg', 1920],
  ['banner-keen-mobile.jpg', '/files/Mob_Slim_Banner_750x850_36.jpg', 750],
  ['banner-delivery.jpg', '/files/1920x300_12_1.jpg', 1920],
  ['banner-delivery-mobile.jpg', '/files/750x430_2_bd290465-d796-4f6e-9bd6-3e2eb966dd14.jpg', 750],
  ['grid-nike.jpg', '/files/Mid_Spot_461x444_1_fcab41e7-1035-4953-baa5-75cf2261e91f.jpg', 1000],
  ['grid-winter.jpg', '/files/Mid-Spot_461x444_5.jpg', 1000],
  ['grid-jordan.png', '/files/Mid_Spot_461x444_1.png', 1000],
  ['banner-returns.jpg', '/files/1920x250.jpg', 1920],
  ['banner-returns-mobile.jpg', '/files/750x300_1.jpg', 750],
  ['grid-nb.jpg', '/files/Mid-Spot_702x444_2.jpg', 1400],
  ['grid-nb-mobile.jpg', '/files/Social_1080x1080_1.jpg', 750],
  ['grid-danner.png', '/files/Lower_Mid_Spot_702x444_3.png', 1400],
  ['grid-danner-mobile.png', '/files/Mobile_Banner_750x850_4d8ab61a-9920-484e-8800-5aa75eee2b38.png', 750],
  ['banner-fred-perry.jpg', '/files/Desktop_Banner_1920x550_10_f3a9fb5a-daee-4936-beb2-04d261e33fda.jpg', 1920],
  ['banner-fred-perry-mobile.jpg', '/files/Mob_Slim_Banner_750x850_42_9.jpg', 750],
  ['app-store.svg', '/files/Download_on_the_App_Store_Badge_US-UK_RGB_blk_092917.svg', null],
  ['google-play.svg', '/files/google-play-badge.svg', null],
  ['pay-visa.svg', '/files/Visa.svg', null],
  ['pay-mastercard.svg', '/files/Mastercard.svg', null],
  ['pay-apple.svg', '/files/Apple.svg', null],
  ['pay-gpay.svg', '/files/G-Pay.svg', null],
  ['pay-paypal.svg', '/files/Paypal.svg', null],
  ['pay-klarna.svg', '/files/Klarna.svg', null],
  ['pay-clearpay.svg', '/files/image_1.svg', null],
  ['pay-shoppay.svg', '/files/Shop-pay.svg', null],
];

/** Product photos: sz_<id>_a / _b (front, hover). */
const PRODUCTS = [
  ['809081', 'sz_809081_a.jpg', 'sz_809081_b.jpg'],
  ['813594', 'sz_813594_a.jpg', 'sz_813594_b.jpg'],
  ['828874', 'sz_828874_a.jpg', 'sz_828874_b.jpg'],
  ['828875', 'sz_828875_a.jpg', 'sz_828875_b.jpg'],
  ['807188', 'sz_807188_a.jpg', 'sz_807188_b.jpg'],
  ['807187', 'sz_807187_a_cd6bb69d-1b83-46d1-8944-c91122652529.jpg', 'sz_807187_b.jpg'],
  ['808982', 'sz_808982_a.jpg', 'sz_808982_b.jpg'],
  ['811766', 'sz_811766_a.jpg', 'sz_811766_b.jpg'],
  ['811767', 'sz_811767_a.jpg', 'sz_811767_b.jpg'],
  ['807189', 'sz_807189_a.jpg', 'sz_807189_b.jpg'],
  ['808981', 'sz_808981_a.jpg', 'sz_808981_b.jpg'],
  ['813576', 'sz_813576_a.jpg', 'sz_813576_b.jpg'],
  ['813617', 'sz_813617_a.jpg', 'sz_813617_b.jpg'],
  ['710699', 'sz_710699_a.jpg', 'sz_710699_b.jpg'],
  ['838743', 'sz_838743_a.jpg', 'sz_838743_b.jpg'],
  ['838742', 'sz_838742_a.jpg', 'sz_838742_b.jpg'],
];
for (const [id, a, b] of PRODUCTS) {
  ASSETS.push([`products/${id}-a.jpg`, `/files/${a}`, 800], [`products/${id}-b.jpg`, `/files/${b}`, 800]);
}

async function exists(file) {
  try {
    return (await stat(file)).size > 0;
  } catch {
    return false;
  }
}

async function fetchOne([local, remote, width]) {
  const file = path.join(ROOT, local);
  if (await exists(file)) return `skip ${local}`;
  const url = `${CDN}${remote}${width ? `?width=${width}` : ''}`;
  const res = await fetch(url, { headers: { 'User-Agent': UA } });
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, Buffer.from(await res.arrayBuffer()));
  return `ok   ${local}`;
}

let failed = 0;
for (let i = 0; i < ASSETS.length; i += 4) {
  const batch = ASSETS.slice(i, i + 4);
  const results = await Promise.allSettled(batch.map(fetchOne));
  results.forEach((r, j) => {
    if (r.status === 'fulfilled') console.log(r.value);
    else {
      failed += 1;
      console.error(`FAIL ${batch[j][0]}: ${r.reason.message}`);
    }
  });
}
console.log(`\n${ASSETS.length - failed}/${ASSETS.length} assets in public/size-demo/`);
process.exit(failed ? 1 : 0);
