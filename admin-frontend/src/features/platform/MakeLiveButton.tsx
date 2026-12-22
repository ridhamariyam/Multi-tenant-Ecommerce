import { useState } from "react";
import { ApiError } from "../../api/client";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import type { useAction } from "../../hooks/useAction";

/**
 * The one way to open a store (Sign-ups and the client's page): opens it to shoppers, starts the
 * paid month, moves the stage to Live and emails the owner. With no first payment recorded, the
 * server refuses and the team confirms first.
 */
export default function MakeLiveButton<T>({ run, action, onDone }: {
  run: (confirmUnpaid: boolean) => Promise<{ data: T }>;
  action: ReturnType<typeof useAction>;
  onDone: (data: T) => void;
}) {
  const [warning, setWarning] = useState<string | null>(null);
  const go = async (confirmUnpaid: boolean) => {
    setWarning(null);
    let unpaid: string | null = null;
    const result = await action.run(
      async () => {
        try {
          return await run(confirmUnpaid);
        } catch (e) {
          if (!(e instanceof ApiError) || e.code !== "FIRST_PAYMENT_MISSING") throw e;
          unpaid = e.message;
          return null;
        }
      },
      null,
      "Could not make the store live",
    );
    if (unpaid) setWarning(unpaid);
    else if (result) {
      action.setStatus({ type: "success", text: "The store is live. The owner is emailed the first time it goes live." });
      onDone(result.data);
    }
  };
  return (
    <>
      <button type="button" className="primary" disabled={action.busy} onClick={() => go(false)}>Make live</button>
      {warning && (
        <ConfirmDialog
          title="No first payment yet"
          message={`${warning} Shoppers can order straight away, and the client's paid month starts only when they pay.`}
          confirmLabel="Make live without payment"
          onCancel={() => setWarning(null)}
          onConfirm={() => go(true)}
        />
      )}
    </>
  );
}
