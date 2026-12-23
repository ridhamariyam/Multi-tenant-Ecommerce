import { Link, Navigate } from "react-router-dom";
import { mySales } from "../../api/clients";
import { useAuth } from "../../auth/AuthContext";
import logoWhite from "../ecommee-auth/logo-white.svg";
import { useApi } from "../../hooks/useApi";
import { useFlag } from "../../flags/FlagsContext";
import { salesLinks } from "../../api/clientLinks";
import ClientLinks from "../client-links/ClientLinks";
import SalesOverviewView from "./SalesOverviewView";
import "../platform/platform.css";
import "./sales.css";

/** app.ecommee.online/admin/sales: a salesperson's own dashboard (their clients and commission). */
export default function SalesDashboard() {
  const { merchant, checking, logout } = useAuth();
  const sales = useApi(() => (merchant ? mySales() : Promise.resolve(null as never)), [merchant?.id]);
  const linksOn = useFlag("client_links");
  if (checking) return <div className="state">Checking your session…</div>;
  if (!merchant) return <Navigate to="/signin" replace />;
  return (
    <div className="sales-page">
      <header className="sales-header">
        <img src={typeof logoWhite === "string" ? logoWhite : (logoWhite as { src: string }).src} alt="Ecommee" height={28} width={134} />
        <nav aria-label="Account">
          <Link to="/brands">My stores</Link>
          <button type="button" onClick={() => logout()}>Sign out</button>
        </nav>
      </header>
      <main className="sales-main">
        <h1>{sales.data ? `Hello, ${sales.data.name.split(" ")[0]}` : "Sales dashboard"}</h1>
        {sales.error && (
          <div className="status status-error" role="alert">
            {sales.error.includes("not set up") ? "This login is not set up as an Ecommee salesperson. Ask the Ecommee team." : sales.error}
          </div>
        )}
        {!sales.data && !sales.error && <p className="muted">Loading your clients…</p>}
        {linksOn && sales.data?.can_create_links && <ClientLinks api={salesLinks} />}
        {sales.data && <SalesOverviewView data={sales.data} />}
      </main>
    </div>
  );
}
