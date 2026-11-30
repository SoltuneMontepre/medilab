import { router } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";

import type { TestReportPage, TestReportSummary } from "../../api";
import { useReloadOnReturn } from "../../focus";
import { useT } from "../../locale";
import { useAction, useRecord } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { testReportPath } from "../documents/documentPath";
import { Badge } from "../shared/Badge";
import { RecordList } from "../shared/RecordList";
import { Screen } from "../shared/Screen";
import { Fact } from "../tasks/TaskRow";
import { reportTone } from "./reportText";

const WAITING = "/test-reports?awaiting=me";

/** The test reports waiting for the person's signature, oldest first. */
export function TestReportsScreen() {
  const t = useT();
  const { call } = useSession();
  const { load, setLoad, reload, refresh } = useRecord<TestReportPage>(WAITING);
  const { problem, run } = useAction();
  useReloadOnReturn(refresh);

  function more() {
    if (load.state !== "ready" || load.value.next_after === null) {
      return Promise.resolve();
    }
    const page = load.value;
    return run(async () => {
      const next = await call<TestReportPage>(`${WAITING}&after=${page.next_after}`);
      if (next) {
        setLoad({
          state: "ready",
          value: { reports: [...page.reports, ...next.reports], next_after: next.next_after },
        });
      }
    });
  }

  return (
    <Screen title={t("reports.title")} scroll={false}>
      <RecordList
        load={load}
        items={load.state === "ready" ? load.value.reports : []}
        keyOf={(report) => report.id}
        renderItem={(report) => <ReportRow report={report} />}
        icon="file-certificate-outline"
        empty={t("reports.empty")}
        onRetry={reload}
        onRefresh={refresh}
        hasMore={load.state === "ready" && load.value.next_after !== null}
        onMore={more}
        footer={
          <ActionProblem problem={problem?.load ?? null} gone={t("reports.empty")} onRetry={() => problem?.retry()} />
        }
      />
    </Screen>
  );
}

function ReportRow({ report }: Readonly<{ report: TestReportSummary }>) {
  const meta = [report.request, `v${report.version}`, report.language_label].filter(Boolean).join(" · ");
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[report.title, report.request, report.customer, report.status_label].filter(Boolean).join(", ")}
      testID="test-report-row"
      style={({ pressed }) => [shared.card, styles.card, pressed && styles.pressed]}
      onPress={() => router.push(testReportPath(report.id))}
    >
      <View style={styles.head}>
        <Text style={[shared.label, styles.name]} numberOfLines={2}>
          {report.title}
        </Text>
        <Badge label={report.status_label} tone={reportTone(report.status)} />
      </View>
      <Fact icon="clipboard-list-outline" text={meta} />
      {!!report.customer && <Fact icon="domain" text={report.customer} />}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: { gap: space.sm },
  pressed: { backgroundColor: colors.primaryLight },
  head: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  name: { flex: 1 },
});
