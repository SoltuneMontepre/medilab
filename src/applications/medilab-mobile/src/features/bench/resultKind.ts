import type { QuantitativeKind } from "../../api";
import type { Locale } from "../../i18n";
import { typedNumber } from "./resultNumber";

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

/** A detection limit with the decimals it is stated with and its unit, as the report prints it in the locale. */
export function limitText(limit: number, unit: string, locale: Locale): string {
  const written = typedNumber(limit, 0);
  const shown = locale === "vi" ? written.replace(".", ",") : written;
  return unit ? `${shown} ${unit}` : shown;
}
