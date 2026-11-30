import { router } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";

import type { ChangeRequestPage, ChangeRequestSummary } from "../../api";
import { useReloadOnReturn } from "../../focus";
import { useT } from "../../locale";
import { useAction, useRecord } from "../../record";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, space } from "../../theme";
import { ActionProblem } from "../connection/ActionProblem";
import { changeRequestPath } from "../documents/documentPath";
import { changeRequestTone } from "../reports/reportText";
import { Badge } from "../shared/Badge";
import { RecordList } from "../shared/RecordList";
import { Screen } from "../shared/Screen";
import { Fact } from "../tasks/TaskRow";

const WAITING = "/change-requests?awaiting=me";

/** The change requests waiting for the person's approval, oldest first. */
export function ChangeRequestsScreen() {
  const t = useT();
  const { call } = useSession();
  const { load, setLoad, reload, refresh } = useRecord<ChangeRequestPage>(WAITING);
  const { problem, run } = useAction();
  useReloadOnReturn(refresh);

  function more() {
    if (load.state !== "ready" || load.value.next_after === null) {
      return Promise.resolve();
    }
    const page = load.value;
    return run(async () => {
      const next = await call<ChangeRequestPage>(`${WAITING}&after=${page.next_after}`);
      if (next) {
        setLoad({
          state: "ready",
          value: {
            change_requests: [...page.change_requests, ...next.change_requests],
            next_after: next.next_after,
          },
        });
      }
    });
  }

  return (
    <Screen title={t("changeRequests.title")} scroll={false}>
      <RecordList
        load={load}
        items={load.state === "ready" ? load.value.change_requests : []}
        keyOf={(item) => item.id}
        renderItem={(item) => <ChangeRequestRow item={item} />}
        icon="file-edit-outline"
        empty={t("changeRequests.empty")}
        onRetry={reload}
        onRefresh={refresh}
        hasMore={load.state === "ready" && load.value.next_after !== null}
        onMore={more}
        footer={
          <ActionProblem
            problem={problem?.load ?? null}
            gone={t("changeRequests.empty")}
            onRetry={() => problem?.retry()}
          />
        }
      />
    </Screen>
  );
}

function ChangeRequestRow({ item }: Readonly<{ item: ChangeRequestSummary }>) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[item.code, item.document_name, item.requested_change, item.status_label]
        .filter(Boolean)
        .join(", ")}
      testID="change-request-row"
      style={({ pressed }) => [shared.card, styles.card, pressed && styles.pressed]}
      onPress={() => router.push(changeRequestPath(item.id))}
    >
      <View style={styles.head}>
        <Text style={[shared.label, styles.name]} numberOfLines={2}>
          {item.code}
        </Text>
        <Badge label={item.status_label} tone={changeRequestTone(item.status)} />
      </View>
      {!!item.document_name && <Fact icon="file-document-outline" text={item.document_name} />}
      <Text style={shared.text} numberOfLines={2}>
        {item.requested_change}
      </Text>
      {!!item.requested_by && <Fact icon="account-outline" text={item.requested_by} />}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: { gap: space.sm },
  pressed: { backgroundColor: colors.primaryLight },
  head: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  name: { flex: 1 },
});
