import { getStore } from "../api/platform";
import { useApi } from "./useApi";

/**
 * Whether the Ecommee team manages this store's design (a code template): its
 * design screens show a note instead of controls. False while loading, or when
 * the store can't be read (e.g. a staff role without store access).
 */
export function useDesignManaged(): boolean {
  const store = useApi(getStore, []);
  return !!store.data?.design_managed;
}
