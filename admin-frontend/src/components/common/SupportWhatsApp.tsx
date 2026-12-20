import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { getStore } from "../../api/platform";
import { useOptionalAuth } from "../../auth/AuthContext";
import type { Store } from "../../types/platform";

/** Ecommee's support line (priority support on every plan). */
export const SUPPORT_WHATSAPP = "919037206737";

export function supportLink(message = "Hi Ecommee, I need help with my store.", number = SUPPORT_WHATSAPP): string {
  return `https://wa.me/${number}?text=${encodeURIComponent(message)}`;
}

export interface SupportDetails {
  store?: string | null;
  storeAddress?: string | null;
  name?: string | null;
  email?: string | null;
  phone?: string | null;
  page?: string | null;
}

/** The message plus who is asking: store, its address, the client's name, email and phone, and the page. */
export function withSupportDetails(message: string, details: SupportDetails): string {
  const lines = [
    ["Store", details.store],
    ["Store address", details.storeAddress],
    ["Name", details.name],
    ["Email", details.email],
    ["Phone", details.phone],
    ["Page", details.page],
  ].filter(([, value]) => !!value).map(([label, value]) => `${label}: ${value}`);
  return lines.length ? `${message}\n\n${lines.join("\n")}` : message;
}

// One store lookup per open store, shared by every support button on the screen.
const storeLookups = new Map<string, Promise<Store | null>>();
function lookupStore(tenantId: string): Promise<Store | null> {
  if (!storeLookups.has(tenantId)) {
    storeLookups.set(tenantId, getStore().then((response) => response.data ?? null).catch(() => {
      storeLookups.delete(tenantId);
      return null;
    }));
  }
  return storeLookups.get(tenantId)!;
}

/** Who is asking for help, for the support message: the open store and the signed-in client. */
function useSupportDetails(): SupportDetails {
  const auth = useOptionalAuth();
  const location = useLocation();
  const tenantId = auth?.user?.tenant_id ?? null;
  const [store, setStore] = useState<Store | null>(null);
  useEffect(() => {
    if (!tenantId) return;
    let live = true;
    void lookupStore(tenantId).then((found) => { if (live) setStore(found); });
    return () => { live = false; };
  }, [tenantId]);
  const person = auth?.merchant ?? auth?.user ?? null;
  return {
    store: store?.name,
    storeAddress: store?.url,
    name: person?.name ?? auth?.user?.name,
    email: person?.email ?? auth?.user?.email,
    phone: person?.phone ?? auth?.user?.phone,
    // The full link to the screen they are on (the router path is part of it).
    page: auth && typeof window !== "undefined" ? `${window.location.origin}${window.location.pathname}` : location.pathname,
  };
}

/** "WhatsApp support": opens a chat with the Ecommee team, with a message ready to send that says who is asking. */
export default function SupportWhatsApp({
  message = "Hi Ecommee, I need help with my store.",
  label = "WhatsApp support",
  className = "btn",
  number,
  iconOnly = false,
}: {
  message?: string;
  label?: string;
  className?: string;
  number?: string;
  /** Only the WhatsApp icon (the header); the label becomes its name and tooltip. */
  iconOnly?: boolean;
}) {
  const details = useSupportDetails();
  return (
    <a
      className={`${className} support-whatsapp`}
      href={supportLink(withSupportDetails(message, details), number || SUPPORT_WHATSAPP)}
      target="_blank"
      rel="noopener noreferrer"
      {...(iconOnly && { "aria-label": label, title: label })}
    >
      <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
        <path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18.2a8.2 8.2 0 0 1-4.2-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.2.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.1-1.2l-.4-.2Z" />
      </svg>
      {!iconOnly && <span>{label}</span>}
    </a>
  );
}
