import { StyleSheet, Text, View } from "react-native";

import type { CheckedTestReport, SmartcaTransaction } from "../../api";
import type { Translate } from "../../i18n";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, radius, space } from "../../theme";
import type { BarAction } from "../shared/ActionBar";
import { Icon } from "../shared/Icon";
import { formatMoment } from "../tasks/taskText";

/** The signing the holder confirms in the VNPT SmartCA app, until it expires, with what MediLab's last check said. */
export function SmartcaWaiting({
  transaction,
  message,
  missing,
}: Readonly<{ transaction: SmartcaTransaction; message: string; missing: boolean }>) {
  const t = useT();
  const { language } = useSession();
  return (
    <View
      style={[styles.notice, styles.block, styles.warning]}
      accessibilityRole="alert"
      testID="report-smartca-waiting"
    >
      <Icon name="cellphone-key" color={colors.warning} />
      <View style={styles.noticeText}>
        <Text style={shared.label}>{t("report.smartcaWaitingTitle")}</Text>
        <Text style={shared.text}>
          {t("report.smartcaWaiting", { time: formatMoment(transaction.expires_at, language) })}
        </Text>
        {!!message && <Text style={shared.detail}>{message}</Text>}
        {missing && <Text style={shared.label}>{t("report.smartcaMissing")}</Text>}
      </View>
    </View>
  );
}

/** The actions of a signing waiting in VNPT SmartCA: opening the app on it again until it expires, and asking MediLab
 * to check it. */
export function smartcaActions(
  { expired, busy, onOpen, onCheck }: { expired: boolean; busy: boolean; onOpen: () => void; onCheck: () => void },
  t: Translate,
): BarAction[] {
  const check: BarAction = {
    key: "check",
    label: t("report.checkSigning"),
    icon: "refresh",
    disabled: busy,
    testID: "report-check-signing",
    onPress: onCheck,
  };
  if (expired) {
    return [check];
  }
  const open: BarAction = {
    key: "open",
    label: t("report.openSmartca"),
    tone: "primary",
    icon: "open-in-new",
    disabled: busy,
    testID: "report-open-smartca",
    onPress: onOpen,
  };
  return [open, check];
}

/** What MediLab's last check of the VNPT SmartCA transaction found once it is no longer waiting. */
export function SmartcaOutcome({ outcome }: Readonly<{ outcome: CheckedTestReport["digital_signing"] }>) {
  if (!outcome.message) {
    return null;
  }
  const signed = outcome.state === "signed";
  return (
    <View
      style={[styles.notice, signed ? styles.success : styles.danger]}
      accessibilityRole="alert"
      testID={`report-signing-${outcome.state}`}
    >
      <Icon
        name={signed ? "check-decagram-outline" : "alert-circle-outline"}
        color={signed ? colors.success : colors.danger}
      />
      <Text style={[shared.label, styles.noticeText]}>{outcome.message}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  notice: {
    flexDirection: "row",
    alignItems: "center",
    gap: space.sm,
    padding: space.md,
    borderRadius: radius.surface,
    borderWidth: 1,
  },
  block: { alignItems: "flex-start" },
  noticeText: { flex: 1, gap: space.xs },
  warning: { borderColor: colors.warning, backgroundColor: colors.warningSoft },
  success: { borderColor: colors.success, backgroundColor: colors.successSoft },
  danger: { borderColor: colors.danger, backgroundColor: colors.dangerSoft },
});
