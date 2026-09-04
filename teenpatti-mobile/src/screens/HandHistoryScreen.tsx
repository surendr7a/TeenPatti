import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useEffect, useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from "react-native";

import { getHandHistory } from "../api/progression";
import type { HandHistoryEntry } from "../api/types";
import type { RootStackParamList } from "../navigation/types";
import { theme } from "../theme";

type Props = NativeStackScreenProps<RootStackParamList, "HandHistory">;

function formatDate(iso: string) {
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" }) +
    " " + d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

export default function HandHistoryScreen(_props: Props) {
  const [hands, setHands] = useState<HandHistoryEntry[] | null>(null);

  useEffect(() => {
    getHandHistory().then(setHands).catch(() => setHands([]));
  }, []);

  if (!hands) {
    return (
      <View style={styles.center}>
        <ActivityIndicator color={theme.text} />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <Text style={styles.title}>📜 Hand History</Text>
      {hands.length === 0 ? (
        <Text style={{ color: theme.textMuted, marginTop: 12 }}>No hands played yet.</Text>
      ) : (
        <FlatList
          data={hands}
          keyExtractor={(h, i) => `${h.room_code}-${h.played_at}-${i}`}
          contentContainerStyle={{ gap: 8, marginTop: 12 }}
          renderItem={({ item }) => (
            <View style={styles.row}>
              <Text style={styles.date}>{formatDate(item.played_at)}</Text>
              <Text style={styles.room}>Room {item.room_code}</Text>
              {item.won ? (
                <Text style={styles.won}>+{item.payout}</Text>
              ) : (
                <Text style={styles.lost}>Lost</Text>
              )}
            </View>
          )}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: theme.bg, padding: 20 },
  center: { flex: 1, backgroundColor: theme.bg, alignItems: "center", justifyContent: "center" },
  title: { color: theme.text, fontWeight: "800", fontSize: 20, marginTop: 8 },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    borderRadius: 14,
    padding: 12,
  },
  date: { color: theme.textMuted, fontSize: 12, flex: 1 },
  room: { color: theme.textMuted, fontSize: 12 },
  won: { color: theme.green, fontWeight: "800", width: 60, textAlign: "right" },
  lost: { color: theme.textMuted, width: 60, textAlign: "right" },
});
