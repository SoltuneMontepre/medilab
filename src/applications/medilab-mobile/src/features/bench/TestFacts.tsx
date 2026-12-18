import { StyleSheet, Text, View } from "react-native";

import type { SampleTest, TestStandards } from "../../api";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, radius, space } from "../../theme";
import { Facts } from "../shared/Facts";
import { formatMoment } from "../tasks/taskText";

/** A sample test at the bench: its lab code, parameter, way of testing, due date, unit, and the standards it is done
 * and compared under, with their warnings. */
export function TestFacts({ test }: Readonly<{ test: SampleTest }>) {
  const t = useT();
  const { language } = useSession();
  const standards = test.standards;
  return (
    <View>
      <Facts
        facts={[
          ["test.code", test.code],
          ["test.parameter", test.parameter],
          ["test.way", test.way],
          ["test.dueDate", test.due_date ? formatMoment(test.due_date, language) : ""],
          ["test.status", test.status],
          ["test.unit", test.unit],
          ["test.method", methodText(standards)],
          ["test.accreditation", accreditationText(standards)],
          ["test.regulation", test.regulation],
          ["test.limit", standards?.comparison ? standards.limit || t("test.noLimit") : ""],
          ["test.lodLoq", standards && (standards.lod || standards.loq) ? `${standards.lod || "–"} / ${standards.loq || "–"}` : ""],
        ]}
      />
      {standards && !standards.has_steps && <Text style={styles.warning}>{t("test.noSteps")}</Text>}
      {!!standards?.warnings.length && (
        <View style={styles.warnings} testID="test-standards-warnings">
          {standards.warnings.map((warning) => (
            <Text key={warning} style={styles.warning}>
              {warning}
            </Text>
          ))}
        </View>
      )}
    </View>
  );
}

function methodText(standards: TestStandards | undefined) {
  if (!standards?.method_code) return "";
  return standards.method_name && standards.method_name !== standards.method_code
    ? `${standards.method_code} · ${standards.method_name}`
    : standards.method_code;
}

function accreditationText(standards: TestStandards | undefined) {
  if (!standards?.accreditation) return "";
  const certificates = standards.certificates.map((certificate) => certificate.code).join(", ");
  if (certificates) return `${standards.accreditation_label}: ${certificates}`;
  if (standards.unlocked_by) return `${standards.accreditation_label} · ${standards.unlocked_by}: ${standards.unlock_reason}`;
  return standards.accreditation_label;
}

const styles = StyleSheet.create({
  warnings: {
    gap: space.xs,
    marginTop: space.sm,
    padding: space.sm,
    borderRadius: radius.surface,
    backgroundColor: colors.warningSoft,
  },
  warning: { ...shared.detail, color: colors.warning },
});
