import { router } from "expo-router";
import { useCallback, useMemo, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import type { CalendarEvent, CalendarEventList } from "../../api";
import { useReloadOnReturn } from "../../focus";
import type { Locale, Translate } from "../../i18n";
import { useLoad } from "../../load";
import { useT } from "../../locale";
import { useSession } from "../../session";
import { styles as shared } from "../../styles";
import { colors, fontSize, layout, radius, space } from "../../theme";
import { LoadNotice } from "../connection/LoadNotice";
import { documentPath } from "../documents/documentPath";
import { calendarKindTone } from "../reports/reportText";
import { Badge } from "../shared/Badge";
import { EmptyState } from "../shared/EmptyState";
import { Icon } from "../shared/Icon";
import { ListTabs, type ListTab } from "../shared/ListTabs";
import { Screen } from "../shared/Screen";
import { Fact } from "../tasks/TaskRow";
import { formatTime } from "../tasks/taskText";

type CalendarView = "day" | "week";

const VIEWS: ListTab<CalendarView>[] = [
  { list: "day", label: "calendar.day", empty: "calendar.emptyDay" },
  { list: "week", label: "calendar.week", empty: "calendar.emptyWeek" },
];

function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function addDays(date: Date, days: number): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
}

function startOfWeek(date: Date): Date {
  const day = date.getDay();
  // Weeks start on Monday (1); Sunday (0) goes back 6 days.
  const diff = day === 0 ? -6 : 1 - day;
  return addDays(date, diff);
}

function dayKey(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function rangeOf(anchor: Date, view: CalendarView): { start: Date; end: Date } {
  if (view === "day") {
    const start = startOfDay(anchor);
    return { start, end: addDays(start, 1) };
  }
  const start = startOfWeek(anchor);
  return { start, end: addDays(start, 7) };
}

function formatRange(start: Date, end: Date, view: CalendarView, language: Locale): string {
  if (view === "day") {
    return start.toLocaleDateString(language, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  }
  const last = addDays(end, -1);
  const firstText = start.toLocaleDateString(language, { day: "numeric", month: "short" });
  const lastText = last.toLocaleDateString(language, { day: "numeric", month: "short", year: "numeric" });
  return `${firstText} – ${lastText}`;
}

function formatDayHeading(value: string, language: Locale): string {
  return new Date(value).toLocaleDateString(language, { weekday: "long", day: "numeric", month: "short" });
}

/** The person's read-only personal calendar, by day or by week: active events they attend, opening each event's task
 * or related document when tapped. */
export function CalendarScreen() {
  const t = useT();
  const { call, language } = useSession();
  const [view, setView] = useState<CalendarView>("day");
  const [anchor, setAnchor] = useState<Date>(() => startOfDay(new Date()));

  const { start, end } = useMemo(() => rangeOf(anchor, view), [anchor, view]);
  const startIso = start.toISOString();
  const endIso = end.toISOString();

  const read = useCallback(async () => {
    const answer = await call<CalendarEventList>(
      `/calendar?start=${encodeURIComponent(startIso)}&end=${encodeURIComponent(endIso)}`,
    );
    return answer?.events ?? [];
  }, [call, startIso, endIso]);

  const { load, reload, refresh } = useLoad(read);
  useReloadOnReturn(refresh);

  const stepDays = view === "day" ? 1 : 7;
  const groups = useMemo(() => groupByDay(load.state === "ready" ? load.value : []), [load]);

  return (
    <Screen title={t("calendar.title")} refreshing={load.state === "loading"} onRefresh={refresh}>
      <View style={styles.controls}>
        <ListTabs tabs={VIEWS} chosen={view} onChoose={setView} />
        <View style={[shared.card, styles.rangeBar]}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={t("calendar.previous")}
            testID="calendar-prev"
            style={({ pressed }) => [styles.navButton, pressed && styles.pressed]}
            onPress={() => setAnchor((current) => addDays(current, -stepDays))}
          >
            <Icon name="chevron-left" size={24} color={colors.primary} />
          </Pressable>
          <View style={styles.rangeCenter}>
            <Text style={styles.rangeText} testID="calendar-range">
              {formatRange(start, end, view, language)}
            </Text>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t("calendar.today")}
              testID="calendar-today"
              style={({ pressed }) => [styles.todayChip, pressed && styles.pressed]}
              onPress={() => setAnchor(startOfDay(new Date()))}
            >
              <Text style={styles.todayText}>{t("calendar.today")}</Text>
            </Pressable>
          </View>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={t("calendar.next")}
            testID="calendar-next"
            style={({ pressed }) => [styles.navButton, pressed && styles.pressed]}
            onPress={() => setAnchor((current) => addDays(current, stepDays))}
          >
            <Icon name="chevron-right" size={24} color={colors.primary} />
          </Pressable>
        </View>
      </View>
      <LoadNotice load={load} gone="" onRetry={reload} />
      {load.state === "ready" && groups.length === 0 && (
        <EmptyState
          icon="calendar-blank-outline"
          text={t(view === "day" ? "calendar.emptyDay" : "calendar.emptyWeek")}
        />
      )}
      {load.state === "ready" &&
        groups.map((group) => (
          <View key={group.key} style={styles.dayGroup}>
            {view === "week" && <Text style={styles.dayHeading}>{formatDayHeading(group.events[0].start, language)}</Text>}
            {group.events.map((event) => (
              <EventCard key={event.id} event={event} language={language} t={t} />
            ))}
          </View>
        ))}
    </Screen>
  );
}

function groupByDay(events: CalendarEvent[]): { key: string; events: CalendarEvent[] }[] {
  const grouped: { key: string; events: CalendarEvent[] }[] = [];
  for (const event of events) {
    const key = dayKey(new Date(event.start));
    const last = grouped[grouped.length - 1];
    if (last && last.key === key) {
      last.events.push(event);
    } else {
      grouped.push({ key, events: [event] });
    }
  }
  return grouped;
}

function EventCard({
  event,
  language,
  t,
}: Readonly<{ event: CalendarEvent; language: Locale; t: Translate }>) {
  const when = event.allday
    ? t("calendar.allDay")
    : `${formatTime(event.start, language)} – ${formatTime(event.stop, language)}`;
  const kindLabel = t(`calendar.kind.${event.kind}`);
  const body = (
    <>
      <View style={styles.eventMain}>
        <View style={styles.head}>
          <Text style={[shared.label, styles.name]} numberOfLines={2}>
            {event.name}
          </Text>
          <Badge label={kindLabel} tone={calendarKindTone(event.kind)} />
        </View>
        <Fact icon="clock-outline" text={when} />
        {!!event.location && <Fact icon="map-marker-outline" text={event.location} />}
        {!!event.document?.code && <Fact icon="file-document-outline" text={event.document.code} />}
      </View>
      {event.document && <Icon name="chevron-right" size={22} color={colors.textMuted} />}
    </>
  );

  if (!event.document) {
    return (
      <View testID={`calendar-event-${event.id}`} style={[shared.card, styles.eventCard]}>
        {body}
      </View>
    );
  }
  const target = event.document;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[event.name, kindLabel, when, event.location, target.code].filter(Boolean).join(", ")}
      testID={`calendar-event-${event.id}`}
      style={({ pressed }) => [shared.card, styles.eventCard, pressed && styles.cardPressed]}
      onPress={() => router.push(documentPath(target))}
    >
      {body}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  controls: { gap: space.sm, marginHorizontal: -space.lg },
  rangeBar: {
    marginHorizontal: space.lg,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: space.xs,
    paddingHorizontal: space.xs,
    gap: space.xs,
  },
  navButton: {
    minWidth: layout.touch,
    minHeight: layout.touch,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: radius.surface,
  },
  rangeCenter: { flex: 1, alignItems: "center", gap: 4, paddingVertical: 4 },
  rangeText: { fontSize: fontSize.base, fontWeight: "600", color: colors.text, textAlign: "center" },
  todayChip: {
    minHeight: 32,
    justifyContent: "center",
    paddingHorizontal: space.md,
    borderRadius: radius.pill,
    backgroundColor: colors.primaryLight,
  },
  todayText: { fontSize: fontSize.xs, fontWeight: "600", color: colors.primary },
  pressed: { opacity: 0.6 },
  dayGroup: { gap: space.sm },
  dayHeading: { fontSize: fontSize.sm, fontWeight: "600", color: colors.textSecondary, marginTop: space.xs },
  eventCard: { flexDirection: "row", alignItems: "center", gap: space.sm },
  cardPressed: { backgroundColor: colors.primaryLight },
  eventMain: { flex: 1, gap: space.xs },
  head: { flexDirection: "row", alignItems: "flex-start", gap: space.sm },
  name: { flex: 1 },
});
