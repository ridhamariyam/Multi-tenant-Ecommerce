import { notFound } from "next/navigation";
import { SUPERADMIN_PAGES } from "../../admin/serverRoutes";
import SuperAdminClientApp from "../SuperAdminClientApp";

type Props = { params: Promise<{ segments?: string[] }> };

const CLIENT_ID = /^[0-9a-f-]{36}$/i;

/** The operator console's pages; anything else is a real 404. */
export default async function SuperAdminPage({ params }: Props) {
  const { segments = [] } = await params;
  const [first, second] = segments;
  const known =
    segments.length === 0 ||
    (segments.length === 1 && SUPERADMIN_PAGES.has(first)) ||
    (segments.length === 2 && first === "clients" && CLIENT_ID.test(second));
  if (!known) notFound();
  return <SuperAdminClientApp />;
}
