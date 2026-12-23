import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { AuthProvider } from "./auth/AuthContext";
import { FlagsProvider, useFlag } from "./flags/FlagsContext";
import { RequireAuth, RequireBrand, RequirePermission } from "./auth/Guards";
import { P } from "./auth/permissions";
import AdminLayout from "./layouts/AdminLayout";
import Login from "./screens/Login";
import { ForgotPassword, ResetPassword } from "./screens/PasswordReset";
import Brands from "./screens/Brands";
import StoreSection from "./features/store/StoreSection";
import CustomiseSection from "./features/customise/CustomiseSection";
import DesignSection from "./features/design/DesignSection";
import TeamSection from "./features/store/TeamSection";
import BillingSection from "./features/billing/BillingSection";
import SetupSection from "./features/setup/SetupSection";
import CampaignsSection from "./features/marketing/CampaignsSection";
import AiStudioSection from "./features/ai/AiStudioSection";
import { Profile, Settings } from "./screens/Account";
import Home from "./features/overview/Home";
import StartWizard from "./features/onboarding/StartWizard";
import OrderSection from "./features/orders/OrderSection";
import OrderDetail from "./features/orders/OrderDetail";
import CustomerSection from "./features/customers/CustomerSection";
import CustomerDetail from "./features/customers/CustomerDetail";
import PaymentSection from "./features/payments/PaymentSection";
import CodSection from "./features/cod/CodSection";
import CouponSection from "./features/coupons/CouponSection";
import ProductSection from "./features/products/ProductSection";
import ProductManager from "./features/products/ProductManager";
import CategorySection from "./features/categories/CategorySection";
import InventorySection from "./features/inventory/InventorySection";
import ReviewSection from "./features/reviews/ReviewSection";
import CmsSection from "./features/cms/CmsSection";
import ShippingSection from "./features/shipping/ShippingSection";
import TaxSection from "./features/tax/TaxSection";
import IntegrationsSection from "./features/settings/IntegrationsSection";
import OnlinePayments from "./features/settings/OnlinePayments";
import UserSection from "./features/users/UserSection";
import AuditLogSection from "./features/audit/AuditLogSection";
import AbandonedCarts from "./features/growth/AbandonedCarts";
import { SoonPage } from "./features/billing/LaunchingSoon";
import Assistant from "./features/growth/Assistant";
import WhatsApp from "./features/growth/WhatsApp";
import OwnDomain from "./features/growth/OwnDomain";
import ProductFeed from "./features/growth/ProductFeed";
import ReportsSection from "./features/reports/ReportsSection";
import ReturnReasonsSection from "./features/returns/ReturnReasonsSection";
import PartnerGate from "./features/partner/PartnerGate";
import JoinPage from "./features/client-links/JoinPage";
import SalesDashboard from "./features/sales/SalesDashboard";
import WhatsAppOrders from "./features/orders/WhatsAppOrders";
import { PartnerLogin, PartnerRegister, PartnerSetup } from "./features/partner/PartnerAuth";
import PartnerPortal, { PartnerTerms } from "./features/partner/PartnerPortal";

const guard = (permission: string | null, element: ReactNode) => (
  <RequirePermission permission={permission ?? undefined} adminOnly={permission === null}>
    {element}
  </RequirePermission>
);

/** The old sign-up page: sign-up now happens in "Start your store" (keeps ?ref= and ?store=). */
function RegisterToStart() {
  const { search } = useLocation();
  return <Navigate to={`/start${search}`} replace />;
}

export function AppRoutes() {
  const aiStudio = useFlag("ai_studio");
  return (
    <Routes>
      <Route path="/signin" element={<Login />} />
      <Route path="/login" element={<Navigate to="/signin" replace />} />
      <Route path="/register" element={<RegisterToStart />} />
      <Route path="/start" element={<StartWizard />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/brands" element={<Brands />} />
      <Route path="/sales" element={<SalesDashboard />} />
      {/* The private link a new client opens. */}
      <Route path="/join/:token" element={<JoinPage />} />
      {/* The Referral Partner portal: its own accounts, off until FEATURE_PARTNERS. */}
      <Route path="/partner/register" element={<PartnerGate><PartnerRegister /></PartnerGate>} />
      <Route path="/partner/login" element={<PartnerGate><PartnerLogin /></PartnerGate>} />
      <Route path="/partner/terms" element={<PartnerGate><PartnerTerms /></PartnerGate>} />
      <Route path="/partner/setup" element={<PartnerGate><PartnerSetup /></PartnerGate>} />
      <Route path="/partner/*" element={<PartnerGate><PartnerPortal /></PartnerGate>} />
      <Route
        element={
          <RequireAuth>
            <AdminLayout />
          </RequireAuth>
        }
      >
        <Route index element={guard(P.dashboard, <Home />)} />
        <Route path="dashboard" element={<Navigate to="/" replace />} />
        <Route path="profile" element={<Profile />} />
        <Route path="settings" element={<Settings />} />
        <Route path="notifications" element={<Navigate to="/" replace />} />
        <Route path="reports" element={guard(P.reports, <ReportsSection />)} />
        <Route path="analytics" element={guard(P.reports, <ReportsSection />)} />
        <Route path="orders" element={guard(P.ordersView, <OrderSection />)} />
        <Route path="orders/:orderId" element={guard(P.ordersView, <OrderDetail />)} />
        <Route path="whatsapp-orders" element={guard(P.ordersView, <WhatsAppOrders />)} />
        <Route path="whatsapp-orders/:ref" element={guard(P.ordersView, <WhatsAppOrders />)} />
        <Route path="customers" element={guard(P.customersView, <CustomerSection />)} />
        <Route path="customers/:customerId" element={guard(P.customersView, <CustomerDetail />)} />
        <Route path="payments" element={guard(P.paymentsView, <PaymentSection />)} />
        <Route path="cod" element={guard(P.paymentsView, <CodSection />)} />
        <Route path="coupons" element={guard(P.couponsView, <CouponSection />)} />
        <Route path="discounts" element={guard(P.couponsView, <CouponSection />)} />
        <Route path="products" element={guard(P.catalogueView, <ProductSection />)} />
        <Route path="products/new" element={guard(P.catalogueView, <ProductManager />)} />
        <Route path="products/:productId" element={guard(P.catalogueView, <ProductManager />)} />
        <Route path="products/:productId/edit" element={guard(P.catalogueView, <ProductManager />)} />
        <Route path="categories" element={guard(P.catalogueView, <CategorySection />)} />
        <Route path="inventory" element={guard(P.catalogueView, <InventorySection />)} />
        <Route path="reviews" element={guard(P.reviewsView, <ReviewSection />)} />
        <Route path="cms" element={guard(P.cmsView, <CmsSection />)} />
        <Route path="banners" element={guard(P.cmsView, <CmsSection />)} />
        <Route path="content" element={guard(P.cmsView, <CmsSection />)} />
        <Route path="delivery" element={guard(P.settingsView, <ShippingSection />)} />
        <Route path="gst" element={guard(P.settingsView, <TaxSection />)} />
        <Route path="return-reasons" element={guard(P.ordersView, <ReturnReasonsSection />)} />
        <Route path="integrations" element={guard(P.settingsView, <IntegrationsSection />)} />
        <Route path="online-payments" element={guard(P.settingsView, <OnlinePayments />)} />
        <Route path="staff" element={guard(null, <UserSection />)} />
        <Route path="users" element={guard(null, <UserSection />)} />
        <Route path="roles" element={guard(null, <UserSection />)} />
        <Route path="activity" element={guard(P.audit, <AuditLogSection />)} />
        <Route path="customise" element={<RequireBrand><CustomiseSection /></RequireBrand>} />
        <Route path="design" element={<RequireBrand><DesignSection /></RequireBrand>} />
        <Route path="store" element={<RequireBrand><StoreSection /></RequireBrand>} />
        <Route path="domains" element={<Navigate to="/domain" replace />} />
        <Route path="team" element={<RequireBrand><TeamSection /></RequireBrand>} />
        <Route path="billing" element={<RequireBrand><BillingSection /></RequireBrand>} />
        <Route path="setup" element={<RequireBrand><SetupSection /></RequireBrand>} />
        <Route path="abandoned-carts" element={guard(P.ordersView, <AbandonedCarts />)} />
        <Route path="product-feed" element={<RequireBrand><ProductFeed /></RequireBrand>} />
        <Route path="domain" element={<RequireBrand><OwnDomain /></RequireBrand>} />
        <Route path="whatsapp" element={<RequireBrand><SoonPage flag="whatsapp_api"><WhatsApp /></SoonPage></RequireBrand>} />
        <Route path="assistant" element={<RequireBrand><SoonPage flag="assistant"><Assistant /></SoonPage></RequireBrand>} />
        <Route path="campaigns" element={guard(P.customersView, <CampaignsSection />)} />
        <Route path="ai-studio" element={aiStudio ? <RequireBrand>{guard(P.catalogueView, <AiStudioSection />)}</RequireBrand> : <Navigate to="/" replace />} />
        <Route path="audit-logs" element={guard(P.audit, <AuditLogSection />)} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

function App() {
  return (
    <FlagsProvider>
      <AuthProvider>
        <BrowserRouter basename="/admin">
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </FlagsProvider>
  );
}

export default App;
