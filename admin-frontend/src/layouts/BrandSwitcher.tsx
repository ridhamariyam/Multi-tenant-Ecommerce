import { useNavigate } from "react-router-dom";
import { getStore, listMyBrands } from "../api/platform";
import { useAuth } from "../auth/AuthContext";
import { isBasic } from "../features/billing/basic";
import { usePlanState } from "../features/billing/PlanGate";
import StoreMark from "../components/common/StoreMark";
import { useApi } from "../hooks/useApi";

/** In merchant mode: which brand is open, and the way back to the brand list. */
export default function BrandSwitcher({ onNavigate }: { onNavigate?: () => void }) {
  const { brandId } = useAuth();
  return brandId ? <OpenBrand brandId={brandId} onNavigate={onNavigate} /> : null;
}

function OpenBrand({ brandId, onNavigate }: { brandId: string; onNavigate?: () => void }) {
  const { leaveBrand } = useAuth();
  const navigate = useNavigate();
  const store = useApi(() => getStore(), [brandId]);
  // Basic includes one store: no switching between brands.
  const plan = usePlanState();
  const basic = plan.ready && isBasic(plan.billing);
  const brands = useApi(() => (basic ? listMyBrands() : Promise.resolve({ success: true, message: "", data: [], meta: null })), [brandId, basic]);
  // Basic includes one store: no switching, unless the account already runs several brands.
  const single = !plan.ready || (basic && (brands.data?.length ?? 0) <= 1);
  return (
    <div className="brand-switcher">
      <span className="brand-switcher-label">Managing</span>
      <span style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
        {store.data && <StoreMark name={store.data.name} iconUrl={store.data.favicon_url} logoUrl={store.data.logo_url} color={store.data.primary_color} size={32} />}
        <strong className="brand-switcher-name">{store.data?.name ?? "…"}</strong>
      </span>
      {!single && <button
        type="button"
        className="brand-switcher-button"
        onClick={() => {
          leaveBrand();
          onNavigate?.();
          navigate("/brands");
        }}
      >
        Switch brand
      </button>}
    </div>
  );
}
