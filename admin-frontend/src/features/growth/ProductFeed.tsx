import { useState } from "react";
import { Link } from "react-router-dom";
import { getProductFeed } from "../../api/growth";
import PageHeader from "../../components/common/PageHeader";
import { useApi } from "../../hooks/useApi";

/** Pro: one feed URL for Meta Commerce Manager and Google Merchant Center. Needs the store's own verified domain. */
export default function ProductFeed() {
  const feed = useApi(getProductFeed, []);
  const [copied, setCopied] = useState(false);
  return (
    <div>
      <PageHeader title="Instagram & Google product feed" subtitle="Your products, kept up to date, for Meta Commerce Manager and Google Merchant Center" />
      {feed.error && <div className="status status-error" role="alert">{feed.error}</div>}
      {feed.data && !feed.data.ready && (
        <section className="panel">
          <p>{feed.data.reason}</p>
          <Link className="btn primary" to="/domain">Set up your own domain</Link>
        </section>
      )}
      {feed.data?.ready && feed.data.feed_url && (
        <section className="panel" aria-labelledby="feed-title">
          <h3 id="feed-title">Your feed URL</h3>
          <p><code className="order-sheet-email">{feed.data.feed_url}</code></p>
          <button
            className="btn"
            onClick={async () => {
              await navigator.clipboard?.writeText(feed.data!.feed_url!);
              setCopied(true);
            }}
          >
            {copied ? "Copied" : "Copy URL"}
          </button>
          <ol className="order-sheet-steps">
            <li><strong>Meta:</strong> Commerce Manager → Catalogue → Data sources → Add items → Data feed → paste the URL and pick a daily schedule.</li>
            <li><strong>Google:</strong> Merchant Center → Products → Add products → Add from a file → Enter a link to your file → paste the URL.</li>
            <li>Both check your domain before they accept the feed: verify <strong>{feed.data.domain}</strong> in each first.</li>
          </ol>
          <p className="muted">The feed lists active products that have a photo and a price. Tagging products in Instagram posts is set up inside Meta, after it approves your shop.</p>
        </section>
      )}
    </div>
  );
}
