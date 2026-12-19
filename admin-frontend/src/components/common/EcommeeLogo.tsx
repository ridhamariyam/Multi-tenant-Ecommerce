import logo from "../../features/ecommee-auth/logo.svg";

const logoSrc = typeof logo === "string" ? logo : (logo as { src: string }).src;

/** The Ecommee logo, as on the log-in page (for the console's own screens: brand list, register, password reset). */
export default function EcommeeLogo({ height = 30 }: { height?: number }) {
  return <img src={logoSrc} alt="Ecommee" height={height} width={Math.round((height * 163) / 34)} style={{ display: "block" }} />;
}
