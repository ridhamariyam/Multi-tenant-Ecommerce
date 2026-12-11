#!/usr/bin/env node
/**
 * Downloads the size.co.uk homepage assets (captured 2026-12-11) used by the
 * Classic template's local reference demo (development only, see src/lib/storefront/sizeDemo.ts).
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
  ['hero-adidas.jpg', '/files/Desktop_Banner_1920x550_1_1.jpg', 1920],
  ['hero-adidas-mobile.jpg', '/files/UPDATED_Mob_Slim_Banner_750x850_22_1.jpg', 750],
  ['banner-gifts.jpg', '/files/Desktop_Feature_Banner_1920x492_44.jpg', 1920],
  ['banner-gifts-mobile.jpg', '/files/Mob_Slim_Banner_750x850_14_3.jpg', 750],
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
  ['banner-delivery.jpg', '/files/1920x300_12_1.jpg', 1920],
  ['banner-delivery-mobile.jpg', '/files/750x430_2_bd290465-d796-4f6e-9bd6-3e2eb966dd14.jpg', 750],
  ['grid-keen.jpg', '/files/Mid-Spot_461_x_444_3_4.jpg', 1000],
  ['grid-winter.png', '/files/Mid_Spot_461x444_3.png', null],
  ['grid-nike.jpg', '/files/Mid_Spot_461x444_1_fcab41e7-1035-4953-baa5-75cf2261e91f.jpg', 1000],
  ['banner-returns.jpg', '/files/1920x250.jpg', 1920],
  ['banner-returns-mobile.jpg', '/files/750x300_1.jpg', 750],
  ['grid-salomon.png', '/files/Lower_Mid_Spot_702x444_4.png', 1400],
  ['grid-salomon-mobile.png', '/files/Email_600x600_18e966b4-885a-410b-8534-07501f29b20c.png', 750],
  ['grid-nb.jpg', '/files/Mid-Spot_702x444_2.jpg', 1400],
  ['grid-nb-mobile.jpg', '/files/Social_1080x1080_1.jpg', 750],
  ['hero-jordan.jpg', '/files/Desktop_Banner_1920x550_6_5769c6c3-cf6d-4744-b57e-032c0e43f471.jpg', 1920],
  ['hero-jordan-mobile.jpg', '/files/Mob_Banner_750x850_6.jpg', 750],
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
  // "Launches" carousel: front and side photos (products/<id>-a, -b) and colourway swatches.
  ['products/810985-a.jpg', '/files/sz_810985_a.jpg', 800],
  ['products/810985-b.jpg', '/files/sz_810985_b.jpg', 800],
  ['swatches/812467.jpg', '/files/sz_812467_a.jpg', 120],
  ['products/812468-a.jpg', '/files/sz_812468_a.jpg', 800],
  ['products/812468-b.jpg', '/files/sz_812468_b.jpg', 800],
  ['products/812467-a.jpg', '/files/sz_812467_a.jpg', 800],
  ['products/812467-b.jpg', '/files/sz_812467_b.jpg', 800],
  ['swatches/810985.jpg', '/files/sz_810985_a.jpg', 120],
  ['products/807371-a.jpg', '/files/sz_807371_a.jpg', 800],
  ['products/807371-b.jpg', '/files/sz_807371_b.jpg', 800],
  ['swatches/798902.jpg', '/files/sz_798902_a_95fe5456-1a27-4c94-aabb-b799d2bfdc56.jpg', 120],
  ['swatches/807370.jpg', '/files/sz_807370_a.jpg', 120],
  ['products/807358-a.jpg', '/files/sz_807358_a.jpg', 800],
  ['products/807358-b.jpg', '/files/sz_807358_b.jpg', 800],
  ['swatches/798889.jpg', '/files/sz_798889_a_aad8dbb5-7f5c-40e9-b369-6034d41fbedf.jpg', 120],
  ['swatches/798890.jpg', '/files/sz_798890_a.jpg', 120],
  ['swatches/798891.jpg', '/files/sz_798891_a.jpg', 120],
  ['products/809081-a.jpg', '/files/sz_809081_a.jpg', 800],
  ['products/809081-b.jpg', '/files/sz_809081_b.jpg', 800],
  ['products/813594-a.jpg', '/files/sz_813594_a.jpg', 800],
  ['products/813594-b.jpg', '/files/sz_813594_b.jpg', 800],
  ['swatches/806059.jpg', '/files/sz_806059_a_bdaf3b8b-e8c3-41ce-9adc-818ced2f1bb7.jpg', 120],
  ['products/828874-a.jpg', '/files/sz_828874_a.jpg', 800],
  ['products/828874-b.jpg', '/files/sz_828874_b.jpg', 800],
  ['swatches/799965.jpg', '/files/sz_799965_a.jpg', 120],
  ['swatches/808979.jpg', '/files/sz_808979_a.jpg', 120],
  ['swatches/808983.jpg', '/files/sz_808983_a.jpg', 120],
  ['products/828875-a.jpg', '/files/sz_828875_a.jpg', 800],
  ['products/828875-b.jpg', '/files/sz_828875_b.jpg', 800],
  ['swatches/828876.jpg', '/files/sz_828876_a.webp', 120],
  ['products/807188-a.jpg', '/files/sz_807188_a.jpg', 800],
  ['products/807188-b.jpg', '/files/sz_807188_b.jpg', 800],
  ['swatches/807189.jpg', '/files/sz_807189_a.jpg', 120],
  ['swatches/807187.jpg', '/files/sz_807187_a_cd6bb69d-1b83-46d1-8944-c91122652529.jpg', 120],
  ['products/807187-a.jpg', '/files/sz_807187_a_cd6bb69d-1b83-46d1-8944-c91122652529.jpg', 800],
  ['products/807187-b.jpg', '/files/sz_807187_b.jpg', 800],
  ['swatches/807188.jpg', '/files/sz_807188_a.jpg', 120],
  ['products/808982-a.jpg', '/files/sz_808982_a.jpg', 800],
  ['products/808982-b.jpg', '/files/sz_808982_b.jpg', 800],
  ['swatches/815278.jpg', '/files/sz_815278_a_b0676c28-c24d-4ab4-96ef-2a7abca599de.jpg', 120],
  ['swatches/808981.jpg', '/files/sz_808981_a.jpg', 120],
  ['products/811766-a.jpg', '/files/sz_811766_a.jpg', 800],
  ['products/811766-b.jpg', '/files/sz_811766_b.jpg', 800],
  ['swatches/811767.jpg', '/files/sz_811767_a.jpg', 120],
  ['products/811767-a.jpg', '/files/sz_811767_a.jpg', 800],
  ['products/811767-b.jpg', '/files/sz_811767_b.jpg', 800],
  ['swatches/811766.jpg', '/files/sz_811766_a.jpg', 120],
  ['products/807189-a.jpg', '/files/sz_807189_a.jpg', 800],
  ['products/807189-b.jpg', '/files/sz_807189_b.jpg', 800],
  ['products/808981-a.jpg', '/files/sz_808981_a.jpg', 800],
  ['products/808981-b.jpg', '/files/sz_808981_b.jpg', 800],
  ['swatches/808982.jpg', '/files/sz_808982_a.jpg', 120],
  // "Clothing" carousel.
  ['products/807383-a.jpg', '/files/sz_807383_a.jpg', 800],
  ['products/807383-b.jpg', '/files/sz_807383_b.jpg', 800],
  ['swatches/807384.jpg', '/files/sz_807384_a.jpg', 120],
  ['products/670240-a.jpg', '/files/sz_670240_a.jpg', 800],
  ['products/670240-b.jpg', '/files/sz_670240_b.jpg', 800],
  ['swatches/670239.jpg', '/files/sz_670239_a_bc813e10-9351-4652-aef1-674eff1eceba.jpg', 120],
  ['swatches/803147.jpg', '/files/sz_803147_a_58b13b91-9f22-44d1-b804-194c9ffc3b00.jpg', 120],
  ['swatches/803148.jpg', '/files/sz_803148_a_ac465ab2-7493-4e4d-b0f6-c9f6127379c8.jpg', 120],
  ['products/811808-a.jpg', '/files/sz_811808_a_fd4484c1-c9f5-483d-99fe-aae9500bcec9.jpg', 800],
  ['swatches/766495.jpg', '/files/sz_766495_a.jpg', 120],
  ['swatches/772670.jpg', '/files/sz_772670_a.jpg', 120],
  ['products/821002-a.jpg', '/files/sz_821002_a.jpg', 800],
  ['products/821002-b.jpg', '/files/sz_821002_b.jpg', 800],
  ['products/813113-a.jpg', '/files/sz_813113_a.jpg', 800],
  ['products/813113-b.jpg', '/files/sz_813113_b.jpg', 800],
  ['products/803190-a.jpg', '/files/sz_803190_a.jpg', 800],
  ['products/803190-b.jpg', '/files/sz_803190_b.jpg', 800],
  ['products/796998-a.jpg', '/files/sz_796998_a.jpg', 800],
  ['products/796998-b.jpg', '/files/sz_796998_b.jpg', 800],
  ['swatches/796932.jpg', '/files/sz_796932_a_13fa17e4-f85d-4dff-99f8-abfbcf50da58.jpg', 120],
  ['products/821003-a.jpg', '/files/sz_821003_a.jpg', 800],
  ['products/821003-b.jpg', '/files/sz_821003_b.jpg', 800],
  ['swatches/813540.jpg', '/files/sz_813540_a.jpg', 120],
  ['products/821000-a.jpg', '/files/sz_821000_a.jpg', 800],
  ['products/821000-b.jpg', '/files/sz_821000_b.jpg', 800],
  ['products/812657-a.jpg', '/files/sz_812657_a.jpg', 800],
  ['products/812657-b.jpg', '/files/sz_812657_b.jpg', 800],
  ['products/731345-a.jpg', '/files/sz_731345_a_75dd9301-9ace-4153-92eb-e84acd51537d.jpg', 800],
  ['swatches/731344.jpg', '/files/sz_731344_a_ebd9ba67-d1af-43c9-8a90-14a2a598bccb.jpg', 120],
  ['products/803338-a.jpg', '/files/sz_803338_a_998c5186-9dd7-4bb4-897d-7fa6d000550b.jpg', 800],
  ['products/811820-a.jpg', '/files/sz_811820_a.jpg', 800],
  ['products/803150-a.jpg', '/files/sz_803150_a_ed89f63f-f028-47ac-96b2-4303874c9d95.jpg', 800],
  ['products/803139-a.jpg', '/files/sz_803139_a.jpg', 800],
  ['products/803139-b.jpg', '/files/sz_803139_b.jpg', 800],
  ['swatches/803138.jpg', '/files/sz_803138_a.jpg', 120],
  ['products/803142-a.jpg', '/files/sz_803142_a.jpg', 800],
  ['products/803142-b.jpg', '/files/sz_803142_b.jpg', 800],
  ['swatches/803141.jpg', '/files/sz_803141_a.jpg', 120],
];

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
