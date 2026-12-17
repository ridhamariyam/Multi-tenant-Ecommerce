import { useState } from "react";
import { getAdsTracking, saveAdsTracking } from "../../api/growth";
import type { AdsTracking as Ads } from "../../api/growth";
import Field from "../../components/common/Field";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

/** Pro: Meta Pixel and Google Analytics IDs, added to the storefront only when filled in. */
export default function AdsTracking() {
  const ads = useApi(getAdsTracking, []);
  return (
    <div>
      <PageHeader title="Ads tracking" subtitle="Let your Instagram, Facebook and Google ads see who visits your store and buys" />
      {ads.error && <div className="status status-error" role="alert">{ads.error}</div>}
      {ads.data && <AdsForm initial={ads.data} />}
      {!ads.data && !ads.error && <div className="state">Loading…</div>}
    </div>
  );
}

function AdsForm({ initial }: { initial: Ads }) {
  const [pixel, setPixel] = useState(initial.meta_pixel_id ?? "");
  const [ga, setGa] = useState(initial.ga_measurement_id ?? "");
  const action = useAction();
  return (
    <section className="panel" aria-labelledby="ads-title">
      <h3 id="ads-title">Your tracking IDs</h3>
      <StatusMessage status={action.status} />
      <form
        className="form"
        onSubmit={async (e) => {
          e.preventDefault();
          await action.run(
            () => saveAdsTracking({ meta_pixel_id: pixel.trim() || null, ga_measurement_id: ga.trim() || null }),
            "Saved. Your store now reports visits and purchases to these accounts.",
            "Could not save",
          );
        }}
      >
        <div className="form-grid">
          <Field label="Meta Pixel ID" hint="In Meta Events Manager → Data sources. Only the number, like 123456789012345.">
            <input value={pixel} onChange={(e) => setPixel(e.target.value)} inputMode="numeric" maxLength={20} placeholder="123456789012345" />
          </Field>
          <Field label="Google Analytics ID" hint="In Google Analytics → Admin → Data streams. Starts with G-.">
            <input value={ga} onChange={(e) => setGa(e.target.value)} maxLength={20} placeholder="G-XXXXXXXXXX" />
          </Field>
        </div>
        <p className="muted">Leave a field empty to switch that tracking off.</p>
        <button className="primary" disabled={action.busy}>Save</button>
      </form>
    </section>
  );
}
