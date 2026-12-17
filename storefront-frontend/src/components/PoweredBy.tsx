/** Basic stores: a small "Powered by Ecommee" line under the footer. */
export default function PoweredBy() {
  return (
    <p style={{ margin: 0, padding: '10px 16px 16px', textAlign: 'center', fontSize: 12, color: '#8a8f98' }}>
      Powered by{' '}
      <a href="https://ecommee.online" target="_blank" rel="noopener" style={{ color: 'inherit' }}>
        Ecommee
      </a>
    </p>
  );
}
