"use client";

import dynamic from "next/dynamic";

const SuperAdminApp = dynamic(() => import("../../superadmin/SuperAdminApp"), {
  ssr: false,
  loading: () => <div className="state">Loading Ecommee Super Admin…</div>,
});

export default function SuperAdminClientApp() {
  return <SuperAdminApp />;
}
