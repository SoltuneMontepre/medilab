import { router } from "expo-router";
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { useBadges } from "../../badges";
import { useT } from "../../locale";
import { usePersonRead } from "../../person";
import { colors, fontSize, radius, space, tints } from "../../theme";
import { Icon } from "../shared/Icon";
import { Sheet } from "../shared/Sheet";
import { apps } from "./apps";

// The tiles a row shows at once; more scroll sideways, with part of the next one showing.
const TILES_SHOWN = 4;
const TILES_SHOWN_SCROLLING = 4.5;
// The most documents a tile counts; more show as this number and a plus.
const MOST_COUNTED = 99;

function countText(count: number): string {
  return count > MOST_COUNTED ? `${MOST_COUNTED}+` : String(count);
}

/** The person's other apps in one row of tiles, each with how many documents wait there for them. */
export function AppShortcuts() {
  const t = useT();
  const person = usePersonRead();
  const { waiting } = useBadges();
  const [width, setWidth] = useState(0);
  const listed = person ? apps(person, t) : [];
  if (!listed.length) {
    return null;
  }
  const tileWidth = width / (listed.length > TILES_SHOWN ? TILES_SHOWN_SCROLLING : TILES_SHOWN);
  return (
    <Sheet testID="home-apps">
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        // Room above the icons for the counts, which a scroll view would cut off.
        contentContainerStyle={styles.row}
        onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
      >
        {listed.map((app, index) => {
          const count = (app.waiting && waiting?.[app.waiting]) || 0;
          return (
            <Pressable
              key={app.testID}
              accessibilityRole="button"
              accessibilityLabel={count ? t("apps.waiting", { app: app.label, count }) : app.label}
              testID={app.testID}
              style={({ pressed }) => [styles.tile, { width: tileWidth }, pressed && styles.pressed]}
              onPress={() => router.push(app.path)}
            >
              <View style={[styles.icon, { backgroundColor: tints[index % tints.length] }]}>
                <Icon name={app.icon} size={26} color={colors.primary} />
                {count > 0 && (
                  <View style={styles.badge}>
                    <Text style={styles.badgeText}>{countText(count)}</Text>
                  </View>
                )}
              </View>
              <Text style={styles.label} numberOfLines={2}>
                {app.label}
              </Text>
            </Pressable>
          );
        })}
      </ScrollView>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  row: { paddingTop: space.sm },
  tile: { alignItems: "center", gap: space.xs, paddingHorizontal: space.xs },
  pressed: { opacity: 0.6 },
  icon: { width: 52, height: 52, borderRadius: radius.surface, alignItems: "center", justifyContent: "center" },
  badge: {
    position: "absolute",
    top: -6,
    right: -8,
    minWidth: 20,
    height: 20,
    borderRadius: radius.pill,
    borderWidth: 2,
    borderColor: colors.surface,
    backgroundColor: colors.danger,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 4,
  },
  badgeText: { fontSize: fontSize.xs, fontWeight: "700", color: colors.textOnPrimary },
  label: { fontSize: fontSize.sm, fontWeight: "500", color: colors.text, textAlign: "center" },
});
