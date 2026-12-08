import { router, useLocalSearchParams } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";

import type { TestRequest, TestRequestSample } from "../../api";
import { useT } from "../../locale";
import { useRecord } from "../../record";
import { styles as shared } from "../../styles";
import { colors, layout, space } from "../../theme";
import { LoadNotice } from "../connection/LoadNotice";
import { samplePath, sampleTestPath, testReportPath } from "../documents/documentPath";
import { ChatterLink } from "../messages/ChatterLink";
import { reportTone, testRequestTone } from "../reports/reportText";
import { Badge } from "../shared/Badge";
import { Facts } from "../shared/Facts";
import { Icon } from "../shared/Icon";
import { LinkRow } from "../shared/LinkRow";
import { RecordHead } from "../shared/RecordHead";
import { AskAssistant } from "../assistant/AskAssistant";
import { Screen } from "../shared/Screen";
import { Sheet } from "../shared/Sheet";
import { Fact } from "../tasks/TaskRow";

/** A test request read-only on Medilab Mobile: its status, expected return date, samples with their tests, reports and
 * chatter. Only people who read every test request receive the customer and the customer's sample names. */
export function TestRequestScreen() {
  const t = useT();
  const { id } = useLocalSearchParams<{ id: string }>();
  const { load, reload, refresh } = useRecord<TestRequest>(`/test-requests/${encodeURIComponent(id)}`);
  const request = load.state === "ready" ? load.value : null;

  return (
    <Screen
      title={request?.code ?? t("testRequest.title")}
      onRefresh={refresh}
      actions={request && <AskAssistant document={{ model: "medilab.test.request", id: request.id, name: request.code }} />}
    >
      <LoadNotice load={load} gone={t("testRequest.gone")} onRetry={reload} />
      {request && (
        <>
          <RecordHead
            title={request.code}
            status={{ label: request.status_label, tone: testRequestTone(request.status) }}
          >
            <View style={styles.badges}>
              {request.priority && <Badge label={t("testRequest.priority")} tone="danger" />}
              {!!request.customer && <Fact icon="domain" text={request.customer} />}
            </View>
          </RecordHead>
          <Sheet title={t("task.info")}>
            <Facts
              facts={[
                ["testRequest.customer", request.customer],
                ["testRequest.requestDate", request.request_date],
                ["testRequest.committedDate", request.committed_date],
              ]}
            />
            {!!request.note && <Text style={shared.text}>{request.note}</Text>}
          </Sheet>
          <Sheet title={t("testRequest.samples")}>
            {!request.samples.length && <Text style={shared.detail}>{t("testRequest.noSamples")}</Text>}
            {request.samples.map((sample, index) => (
              <View key={sample.id} style={index > 0 ? styles.divided : undefined}>
                <SampleBlock sample={sample} />
              </View>
            ))}
          </Sheet>
          {request.reports.length > 0 && (
            <Sheet title={t("testRequest.reports")}>
              {request.reports.map((report, index) => (
                <View key={report.id} style={index > 0 ? styles.divided : undefined}>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={[report.title, report.status_label].filter(Boolean).join(", ")}
                    testID={`request-report-${report.id}`}
                    style={({ pressed }) => [styles.reportRow, pressed && styles.pressed]}
                    onPress={() => router.push(testReportPath(report.id))}
                  >
                    <Icon name="file-certificate-outline" size={22} color={colors.primary} />
                    <View style={styles.reportBody}>
                      <Text style={shared.label}>{report.title}</Text>
                      <Text style={shared.detail}>
                        {t("testRequest.reportVersion", { version: report.version, status: report.status_label })}
                      </Text>
                    </View>
                    <Badge label={report.status_label} tone={reportTone(report.status)} />
                    <Icon name="chevron-right" size={22} color={colors.textMuted} />
                  </Pressable>
                </View>
              ))}
            </Sheet>
          )}
          <Sheet>
            <ChatterLink document={{ model: "medilab.test.request", id: request.id, code: request.code }} />
          </Sheet>
          <View style={styles.readOnly}>
            <Icon name="lock-outline" size={18} />
            <Text style={[shared.detail, styles.readOnlyText]} testID="test-request-read-only">
              {t("testRequest.readOnly")}
            </Text>
          </View>
        </>
      )}
    </Screen>
  );
}

function SampleBlock({ sample }: Readonly<{ sample: TestRequestSample }>) {
  const detail = [sample.sample_type, sample.customer_sample_name, sample.status].filter(Boolean).join(" · ");
  return (
    <View style={styles.sampleBlock}>
      <LinkRow
        icon="flask-outline"
        label={sample.code || sample.sample_type}
        detail={detail}
        testID={`request-sample-${sample.id}`}
        onPress={() => router.push(samplePath(sample.id))}
      />
      {sample.tests.length > 0 && (
        <View style={styles.tests}>
          {sample.tests.map((test) => (
            <Pressable
              key={test.id}
              accessibilityRole="button"
              accessibilityLabel={[sample.code, test.parameter, test.status].filter(Boolean).join(", ")}
              testID={`request-test-${test.id}`}
              style={({ pressed }) => [styles.testRow, pressed && styles.pressed]}
              onPress={() => router.push(sampleTestPath(test.id))}
            >
              <Text style={[shared.text, styles.testName]} numberOfLines={1}>
                {test.parameter}
              </Text>
              {!!test.status && <Text style={shared.detail}>{test.status}</Text>}
              <Icon name="chevron-right" size={18} color={colors.textMuted} />
            </Pressable>
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  badges: { gap: space.xs },
  divided: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border, paddingTop: space.sm },
  sampleBlock: { gap: space.xs },
  tests: { paddingLeft: space.lg, gap: 2 },
  testRow: {
    minHeight: layout.touch,
    flexDirection: "row",
    alignItems: "center",
    gap: space.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
  },
  testName: { flex: 1 },
  reportRow: { minHeight: layout.touch, flexDirection: "row", alignItems: "center", gap: space.sm, paddingVertical: 4 },
  reportBody: { flex: 1, gap: 2 },
  pressed: { opacity: 0.6 },
  readOnly: { flexDirection: "row", gap: space.sm, alignItems: "center" },
  readOnlyText: { flex: 1 },
});
