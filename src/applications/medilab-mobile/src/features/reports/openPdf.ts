import { File, Paths } from "expo-file-system";
import { startActivityAsync } from "expo-intent-launcher";
import { Linking, Platform } from "react-native";

import { ApiError, UnreachableError } from "../../api";
import type { Locale } from "../../i18n";

const PDF_TYPE = "application/pdf";
// Android's FLAG_GRANT_READ_URI_PERMISSION, so the PDF viewer reads the file the app downloaded.
const GRANT_READ_URI = 1;

function safePdfFilename(name: string): string {
  const cleaned = name.replace(/[^A-Za-z0-9._-]/g, "_");
  return cleaned.toLowerCase().endsWith(".pdf") ? cleaned : `${cleaned || "report"}.pdf`;
}

/** Downloads a report PDF with the phone's key and opens it in the system viewer (or a browser tab on web). */
export async function openReportPdf(
  uri: string,
  headers: Record<string, string>,
  language: Locale,
  name: string,
): Promise<void> {
  const requestHeaders = { ...headers, Accept: PDF_TYPE, "Accept-Language": language };
  if (Platform.OS === "web") {
    let response: Response;
    try {
      response = await fetch(uri, { headers: requestHeaders });
    } catch {
      throw new UnreachableError();
    }
    if (!response.ok) {
      const answer = await response.json().catch(() => null);
      if (answer?.error?.code) {
        throw new ApiError(answer.error.code, answer.error.message, response.status);
      }
      throw new UnreachableError();
    }
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    if (typeof window !== "undefined" && typeof window.open === "function") {
      window.open(objectUrl, "_blank", "noopener,noreferrer");
      return;
    }
    await Linking.openURL(objectUrl);
    return;
  }

  const pdf = new File(Paths.cache, safePdfFilename(name));
  if (pdf.exists) {
    pdf.delete();
  }
  try {
    await File.downloadFileAsync(uri, pdf, { headers: requestHeaders, idempotent: true });
  } catch {
    throw new UnreachableError();
  }
  if (Platform.OS === "android") {
    await startActivityAsync("android.intent.action.VIEW", {
      data: pdf.contentUri,
      type: PDF_TYPE,
      flags: GRANT_READ_URI,
    });
    return;
  }
  await Linking.openURL(pdf.uri);
}
