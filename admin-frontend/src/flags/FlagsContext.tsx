import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { getPlatformFlags } from "../api/flags";
import type { PlatformFlag, PlatformFlags } from "../api/flags";

// Off until the API says otherwise, so a parked feature never flashes on screen.
const ALL_OFF: PlatformFlags = { shiprocket: false, ai_studio: false };

const FlagsContext = createContext<PlatformFlags>(ALL_OFF);

/** Every parked feature on: what the console tests run with (the API tests force them on too). */
export const ALL_ON: PlatformFlags = { shiprocket: true, ai_studio: true, public_signup: true };

/** Loads the flags once. `fixed` skips the request (tests, previews). */
export function FlagsProvider({ children, fixed }: { children: ReactNode; fixed?: PlatformFlags }) {
  const [flags, setFlags] = useState<PlatformFlags>(fixed ?? ALL_OFF);
  useEffect(() => {
    if (fixed) return;
    let live = true;
    getPlatformFlags()
      .then((r) => live && r.data && setFlags({ ...ALL_OFF, ...r.data }))
      .catch(() => undefined); // keep everything parked
    return () => {
      live = false;
    };
  }, [fixed]);
  return <FlagsContext.Provider value={flags}>{children}</FlagsContext.Provider>;
}

export const useFlags = () => useContext(FlagsContext);
export const useFlag = (flag: PlatformFlag) => useContext(FlagsContext)[flag];
