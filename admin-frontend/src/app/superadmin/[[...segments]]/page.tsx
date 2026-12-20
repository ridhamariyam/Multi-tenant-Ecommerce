import { notFound } from "next/navigation";
import SuperAdminClientApp from "../SuperAdminClientApp";

type Props = { params: Promise<{ segments?: string[] }> };

/** The operator console's pages; anything else is a real 404. */
const PAGES = new Set(["login", "clients", "emails", "inbox", "sales", "plans", "domains", "applications", "partners", "accounts", "system"]);
const CLIENT_ID = /^[0-9a-f-]{36}$/i;

export default async function SuperAdminPage({ params }: Props) {
  const { segments = [] } = await params;
  const [first, second] = segments;
  const known =
    segments.length === 0 ||
    (segments.length === 1 && PAGES.has(first)) ||
    (segments.length === 2 && first === "clients" && CLIENT_ID.test(second));
  if (!known) notFound();
  return <SuperAdminClientApp />;
}
