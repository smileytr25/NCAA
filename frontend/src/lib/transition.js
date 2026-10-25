import { formatNumber } from "./formatters";

export const percent = (value) => value == null ? "—" : `${formatNumber(value)}%`;
export const signed = (value) => value == null ? "—" : `${value > 0 ? "+" : ""}${formatNumber(value, 2)}`;
