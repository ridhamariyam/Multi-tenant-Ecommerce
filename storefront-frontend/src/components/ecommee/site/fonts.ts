import { Bricolage_Grotesque, Hanken_Grotesk } from 'next/font/google';

/* The Ecommee website's type: Bricolage Grotesque for headings (its chunky,
   rounded letters echo the wordmark), Hanken Grotesk for reading. Both SIL OFL,
   self-hosted by next/font with metric fallbacks, so text never shifts. */
export const display = Bricolage_Grotesque({
  subsets: ['latin'],
  weight: ['600', '800'],
  variable: '--e-font-display',
  display: 'swap',
});

export const body = Hanken_Grotesk({
  subsets: ['latin'],
  weight: ['400', '500', '700'],
  variable: '--e-font-body',
  display: 'swap',
});

export const fontVars = `${display.variable} ${body.variable}`;
