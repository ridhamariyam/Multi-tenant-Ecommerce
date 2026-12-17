import Script from 'next/script';

/**
 * Meta Pixel and Google Analytics, only for a Pro store that filled in its IDs
 * (the API sends `ads` as null otherwise, so nothing loads on Basic).
 * The IDs are validated by the API (digits / G-XXXX), never free text.
 */
export default function AdsTracking({ pixelId, gaId }: { pixelId: string | null; gaId: string | null }) {
  const pixel = pixelId && /^\d{6,20}$/.test(pixelId) ? pixelId : null;
  const ga = gaId && /^G-[A-Z0-9]{4,16}$/.test(gaId) ? gaId : null;
  return (
    <>
      {pixel && (
        <Script id="meta-pixel" strategy="afterInteractive">
          {`!function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?n.callMethod.apply(n,arguments):n.queue.push(arguments)};if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}(window,document,'script','https://connect.facebook.net/en_US/fbevents.js');fbq('init','${pixel}');fbq('track','PageView');`}
        </Script>
      )}
      {ga && (
        <>
          <Script id="ga-loader" src={`https://www.googletagmanager.com/gtag/js?id=${ga}`} strategy="afterInteractive" />
          <Script id="ga-init" strategy="afterInteractive">
            {`window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}gtag('js',new Date());gtag('config','${ga}');`}
          </Script>
        </>
      )}
    </>
  );
}
