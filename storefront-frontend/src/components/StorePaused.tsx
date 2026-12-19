/** Shown while the Ecommee team has paused a store (a missed payment). Polite, and nothing about why. */
export default function StorePaused() {
  return (
    <main
      style={{
        minHeight: '100dvh',
        display: 'grid',
        placeItems: 'center',
        padding: '24px 16px',
        fontFamily: 'Inter, Helvetica, Arial, sans-serif',
        textAlign: 'center',
        color: '#0d133c',
        background: '#fff',
      }}
    >
      <div style={{ maxWidth: 440 }}>
        <h1 style={{ fontSize: 28, margin: '0 0 12px' }}>We&apos;ll be back soon</h1>
        <p style={{ margin: 0, lineHeight: 1.6, color: '#555' }}>
          This store is temporarily unavailable. Please check back a little later. Thank you for your patience.
        </p>
      </div>
    </main>
  );
}
