import type { QuantitativeKind } from "../../api";
import type { Locale } from "../../i18n";
import { measuredDecimals } from "./resultNumber";

/** The kind a number suggests, as MediLab suggests it: not detected below the LOD, below the LOQ under the LOQ, and a
 * measured value otherwise; without an LOD only below the LOQ is suggested. */
export function suggestKind(value: number, lod: number | null, loq: number | null): QuantitativeKind {
  if (lod !== null && value < lod) {
    return "not_detected";
  }
  if (loq !== null && value < loq) {
    return "below_loq";
  }
  return "measured";
}

// The most decimals JavaScript writes a number with.
const MOST_WRITTEN_DECIMALS = 100;

/** A detection limit with all the decimals it is stated with and its unit, as the report prints it in the locale. */
export function limitText(limit: number, unit: string, locale: Locale): string {
  const written = limit.toFixed(Math.min(measuredDecimals(limit), MOST_WRITTEN_DECIMALS));
  const shown = locale === "vi" ? written.replace(".", ",") : written;
  return unit ? `${shown} ${unit}` : shown;
}
