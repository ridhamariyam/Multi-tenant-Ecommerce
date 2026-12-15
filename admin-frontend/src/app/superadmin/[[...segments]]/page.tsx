import { notFound } from "next/navigation";
import SuperAdminClientApp from "../SuperAdminClientApp";

type Props = { params: Promise<{ segments?: string[] }> };

/** The operator console: /superadmin and /superadmin/login. */
export default async function SuperAdminPage({ params }: Props) {
  const { segments = [] } = await params;
  const known = segments.length === 0 || (segments.length === 1 && segments[0] === "login");
  if (!known) notFound();
  return <SuperAdminClientApp />;
}
