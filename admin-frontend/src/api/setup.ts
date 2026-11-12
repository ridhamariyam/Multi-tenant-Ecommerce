import { request } from "./client";

export interface SetupItem {
  key: string;
  group: string;
  title: string;
  detail: string;
  done: boolean;
  required: boolean;
  path: string;
}

export interface Setup {
  items: SetupItem[];
  required_done: number;
  required_total: number;
  ready_to_sell: boolean;
}

export const getSetup = () => request<Setup>("/brand/setup");
