import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "../auth/AuthContext";
import PlatformConsole from "../features/platform/PlatformConsole";
import { FlagsProvider } from "../flags/FlagsContext";
import SuperAdminLogin from "./SuperAdminLogin";

/** Paths are relative to /superadmin, the operator console's own home (apart from /admin). */
export function SuperAdminRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<SuperAdminLogin />} />
      <Route path="/*" element={<PlatformConsole />} />
    </Routes>
  );
}

export default function SuperAdminApp() {
  return (
    <FlagsProvider>
      <AuthProvider>
        <BrowserRouter basename="/superadmin">
          <SuperAdminRoutes />
        </BrowserRouter>
      </AuthProvider>
    </FlagsProvider>
  );
}
