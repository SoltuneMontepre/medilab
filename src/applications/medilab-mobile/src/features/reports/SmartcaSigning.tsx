import { StyleSheet, Text, View } from "react-native";

import type { CheckedTestReport, SmartcaTransaction } from "../../api";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, radius, space } from "../../theme";
import { Button } from "../shared/Button";
import { Icon } from "../shared/Icon";
import { Sheet } from "../shared/Sheet";
import { formatMoment } from "../tasks/taskText";

/** The signing the holder confirms in the VNPT SmartCA app: opening the app on it again until it expires, and asking
 * MediLab to check it. */
export function SmartcaWaiting({
  transaction,
  expired,
  message,
  missing,
  busy,
  onOpen,
  onCheck,
}: Readonly<{
  transaction: SmartcaTransaction;
  expired: boolean;
  message: string;
  missing: boolean;
  busy: boolean;
  onOpen: () => void;
  onCheck: () => void;
}>) {
  const t = useT();
  const { language } = useSession();
  return (
    <Sheet title={t("report.smartcaWaitingTitle")}>
      <Text style={shared.text} testID="report-smartca-waiting">
        {t("report.smartcaWaiting", { time: formatMoment(transaction.expires_at, language) })}
      </Text>
      {!!message && <Text style={shared.detail}>{message}</Text>}
      {missing && (
        <View style={[styles.notice, styles.warning]} accessibilityRole="alert">
          <Icon name="cellphone-arrow-down" color={colors.warning} />
          <Text style={[shared.label, styles.noticeText]}>{t("report.smartcaMissing")}</Text>
        </View>
      )}
      {!expired && (
        <Button
          label={t("report.openSmartca")}
          icon="open-in-new"
          tone="primary"
          disabled={busy}
          testID="report-open-smartca"
          onPress={onOpen}
        />
      )}
      <Button
        label={t("report.checkSigning")}
        icon="refresh"
        disabled={busy}
        testID="report-check-signing"
        onPress={onCheck}
      />
    </Sheet>
  );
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
  noticeText: { flex: 1 },
  warning: { borderColor: colors.warning, backgroundColor: colors.warningSoft },
  success: { borderColor: colors.success, backgroundColor: colors.successSoft },
  danger: { borderColor: colors.danger, backgroundColor: colors.dangerSoft },
});
