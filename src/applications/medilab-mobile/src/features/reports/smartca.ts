import * as Linking from "expo-linking";
import { Platform } from "react-native";

import type { SmartcaTransaction } from "../../api";

// The store pages of the VNPT SmartCA app.
const STORE_PAGES = {
  ios: "https://apps.apple.com/app/id1540522462",
  android: "https://play.google.com/store/apps/details?id=com.vnptit.vnpt_kyso_v2",
};

/** The link that opens the VNPT SmartCA app on the transaction, as VNPT's deeplink SDK builds it. */
export function smartcaLink(transaction: SmartcaTransaction): string {
  const tranId = encodeURIComponent(transaction.tran_code);
  const clientId = encodeURIComponent(transaction.client_id);
  return `vnptsmartca://smartca.vnpt.vn/?action=getTransactionDetail&tranId=${tranId}&clientId=${clientId}`;
}

async function openInstalled(link: string): Promise<boolean> {
  if (!(await Linking.canOpenURL(link))) {
    return false;
  }
  await Linking.openURL(link);
  return true;
}

/** Opens the VNPT SmartCA app on the transaction, or its store page when the phone does not have it. Whether the app
 * opened. */
export async function openSmartca(transaction: SmartcaTransaction): Promise<boolean> {
  const opened = await openInstalled(smartcaLink(transaction)).catch(() => false);
  if (!opened) {
    await Linking.openURL(Platform.OS === "ios" ? STORE_PAGES.ios : STORE_PAGES.android).catch(() => undefined);
  }
  return opened;
}
