import type { ReactNode } from "react";
import logo from "./logo.svg";
import "./ecommee-auth.css";

/** The Ecommee website (ecommee.online), where the logo leads back to. */
export const SITE_URL = process.env.NEXT_PUBLIC_ECOMMEE_SITE_URL ?? "https://ecommee.online";

const logoSrc = typeof logo === "string" ? logo : (logo as { src: string }).src;

/**
 * Log in and sign up in the Ecommee website's look: its logo, the kasavu gold
 * stripe, ink navy and its two typefaces. A navy panel says what the page is
 * for; the form sits beside it (above it on phones, the panel kept short).
 */
export default function AuthShell({ title, lead, points, aside, wide = false, children }: {
  title: string;
  lead: string;
  points: string[];
  /** The header's right-hand link, e.g. "New to Ecommee? Sign up". */
  aside?: ReactNode;
  /** The sign-up's longer steps get a wider form column. */
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="eauth">
      <header className="eauth-header">
        <a href={SITE_URL} className="eauth-logo" aria-label="Ecommee home">
          <img src={logoSrc} alt="Ecommee" width={163} height={34} />
        </a>
        {aside && <div className="eauth-aside">{aside}</div>}
      </header>
      <div className="eauth-kasavu" aria-hidden="true" />
      <div className={`eauth-body${wide ? " eauth-body-wide" : ""}`}>
        <section className="eauth-panel" aria-label="About this page">
          <p className="eauth-title">{title}</p>
          <p className="eauth-lead">{lead}</p>
          <ul className="eauth-points">
            {points.map((point) => (
              <li key={point}>
                <span className="eauth-tick" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round"><path d="m6 12.5 4 4 8-9" /></svg>
                </span>
                {point}
              </li>
            ))}
          </ul>
        </section>
        <main className="eauth-main">{children}</main>
      </div>
    </div>
  );
}
