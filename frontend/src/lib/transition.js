import { formatNumber } from "./formatters";

export const percent = (value) => value == null ? "—" : `${formatNumber(value)}%`;
export const signed = (value, digits = 2) => value == null ? "—" : `${value > 0 ? "+" : ""}${formatNumber(value, digits)}`;
