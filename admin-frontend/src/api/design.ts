import { request } from "./client";

/** A Classic store's design: the storefront's header, home blocks and footer content (JSON). */
export type DesignContent = { header: Record<string, unknown>; home: Record<string, unknown>[]; footer?: Record<string, unknown>; [key: string]: unknown };

export interface StoreDesign {
  draft: DesignContent | null;
  published: DesignContent | null;
  draft_updated_at: string | null;
  published_at: string | null;
}

export const getDesign = () => request<StoreDesign>("/brand/design");
export const saveDesignDraft = (content: DesignContent) => request<StoreDesign>("/brand/design/draft", { method: "PUT", body: { content } });
export const discardDesignDraft = () => request<StoreDesign>("/brand/design/draft", { method: "DELETE" });
export const publishDesign = () => request<StoreDesign>("/brand/design/publish", { method: "POST" });
export const resetDesign = () => request<StoreDesign>("/brand/design", { method: "DELETE" });
export const designPreview = () => request<{ token: string; expires_at: string }>("/brand/design/preview", { method: "POST" });

/** The store's original design from code, served by the storefront itself (public, like the store). */
export async function getDesignTemplate(storeUrl: string): Promise<DesignContent | null> {
  const response = await fetch(`${storeUrl.replace(/\/$/, "")}/design-template`, { cache: "no-store" });
  if (!response.ok) return null;
  return ((await response.json()) as { template: DesignContent | null }).template;
}
