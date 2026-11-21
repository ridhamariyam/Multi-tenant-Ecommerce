import { notFound, redirect } from "next/navigation";
import AdminClientApp from "../AdminClientApp";
import { isExistingAdminRoute } from "../serverRoutes";

type Props = { params: Promise<{ segments?: string[] }> };

export default async function AdminPage({ params }: Props) {
  const { segments = [] } = await params;

  if (segments.length === 1 && segments[0] === "dashboard") redirect("/admin");
  if (segments.length === 1 && segments[0] === "login") redirect("/admin/signin");
  if (segments.length === 1 && segments[0] === "notifications") redirect("/admin");
  if (!isExistingAdminRoute(segments)) notFound();

  return <AdminClientApp />;
}
