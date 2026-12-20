import { download } from "./client";

/** Everything the store holds (orders, products, stock, payments, customers, reviews) as one Excel file. */
export const downloadAllData = () => download("/admin/export/all", {}, "store-data.xlsx");
