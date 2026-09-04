import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from "react-native";

import { getAchievements, getLeaderboard } from "../api/progression";
import type { Achievement, LeaderboardRow } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import type { RootStackParamList } from "../navigation/types";
import { theme } from "../theme";

type Props = NativeStackScreenProps<RootStackParamList, "Leaderboard">;

export default function LeaderboardScreen(_props: Props) {
  const { user } = useAuth();
  const [rows, setRows] = useState<LeaderboardRow[] | null>(null);
  const [achievements, setAchievements] = useState<Achievement[]>([]);

  const refetch = useCallback(async () => {
    const [lb, ach] = await Promise.all([getLeaderboard(), getAchievements()]);
    setRows(lb);
    setAchievements(ach);
  }, []);

  useEffect(() => {
    refetch().catch(() => {});
  }, [refetch]);

  if (!rows) {
    return (
      <View style={styles.center}>
        <ActivityIndicator color={theme.text} />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <Text style={styles.sectionTitle}>🏆 Leaderboard</Text>
      {rows.length === 0 ? (
        <Text style={{ color: theme.textMuted, marginBottom: 16 }}>
          No hands played yet — the leaderboard fills in after the first game.
        </Text>
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(r) => String(r.user_id)}
          contentContainerStyle={{ gap: 8, marginVertical: 12 }}
          renderItem={({ item, index }) => (
            <View
              style={[
                styles.row,
                item.user_id === user?.id && { borderColor: theme.amber },
              ]}
            >
              <Text style={styles.rank}>{index + 1}</Text>
              <Text style={{ fontSize: 20 }}>{item.avatar_emoji}</Text>
              <Text style={styles.rowName}>
                {item.nickname}{item.user_id === user?.id ? " (You)" : ""}
              </Text>
              <Text style={styles.rowStat}>{item.hands_won}/{item.hands_played} won</Text>
              <Text style={styles.rowScore}>{item.total_score}</Text>
            </View>
          )}
        />
      )}

      <Text style={styles.sectionTitle}>Your Achievements</Text>
      <FlatList
        data={achievements}
        keyExtractor={(a) => a.slug}
        numColumns={2}
        columnWrapperStyle={{ gap: 10 }}
        contentContainerStyle={{ gap: 10, marginTop: 8 }}
        renderItem={({ item }) => (
          <View style={[styles.badge, !item.unlocked && styles.badgeLocked]}>
            <Text style={{ fontSize: 26 }}>{item.icon}</Text>
            <Text style={styles.badgeName}>{item.name}</Text>
            <Text style={styles.badgeDesc}>{item.description}</Text>
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: theme.bg, padding: 20 },
  center: { flex: 1, backgroundColor: theme.bg, alignItems: "center", justifyContent: "center" },
  sectionTitle: { color: theme.text, fontWeight: "800", fontSize: 18, marginTop: 8 },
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
  rank: { color: theme.textMuted, width: 20, textAlign: "center", fontVariant: ["tabular-nums"] },
  rowName: { color: theme.text, fontWeight: "600", flex: 1 },
  rowStat: { color: theme.textMuted, fontSize: 12 },
  rowScore: { color: theme.amber, fontWeight: "800", width: 50, textAlign: "right" },
  badge: {
    flex: 1,
    alignItems: "center",
    gap: 4,
    backgroundColor: "rgba(245,197,24,0.08)",
    borderWidth: 1,
    borderColor: "rgba(245,197,24,0.3)",
    borderRadius: 14,
    padding: 12,
  },
  badgeLocked: { backgroundColor: theme.card, borderColor: theme.cardBorder, opacity: 0.4 },
  badgeName: { color: theme.text, fontWeight: "700", fontSize: 12, textAlign: "center" },
  badgeDesc: { color: theme.textMuted, fontSize: 10, textAlign: "center" },
});
