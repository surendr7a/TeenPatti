import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Text, TouchableOpacity, View } from "react-native";

import { getReveal } from "../api/reveal";
import { resetRoom } from "../api/rooms";
import type { RevealState } from "../api/types";
import { hapticWin } from "../haptics";
import type { RootStackParamList } from "../navigation/types";
import { theme } from "../theme";

type Props = NativeStackScreenProps<RootStackParamList, "FinalReveal">;

export default function FinalRevealScreen({ route, navigation }: Props) {
  const { roomCode } = route.params;
  const [state, setState] = useState<RevealState | null>(null);
  const [busy, setBusy] = useState(false);

  const refetch = useCallback(async () => {
    setState(await getReveal(roomCode));
  }, [roomCode]);

  useEffect(() => {
    refetch();
  }, [refetch]);

  useEffect(() => {
    if (!state) return;
    const iWon = state.payouts.some((p) => p.player_id === state.current_player_id);
    if (iWon) hapticWin();
  }, [state]);

  const handlePlayAgain = async () => {
    setBusy(true);
    try {
      await resetRoom(roomCode);
      navigation.replace("Room", { roomCode });
    } finally {
      setBusy(false);
    }
  };

  if (!state) {
    return (
      <View style={styles.center}>
        <ActivityIndicator color={theme.text} />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <Text style={styles.title}>🏁 Final Results</Text>

      <FlatList
        data={state.players}
        keyExtractor={(p) => String(p.id)}
        contentContainerStyle={{ gap: 10, marginVertical: 16 }}
        renderItem={({ item }) => {
          const payout = state.payouts.find((p) => p.player_id === item.id)?.amount ?? 0;
          const isWinner = payout > 0;
          return (
            <View
              style={[
                styles.playerCard,
                { borderColor: item.avatar_color },
                isWinner && styles.winnerCard,
              ]}
            >
              <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
                <Text style={{ fontSize: 24 }}>{item.avatar_emoji}</Text>
                <Text style={styles.playerName}>
                  {item.display_name} {isWinner ? `🏆 Won ${payout}` : ""}
                </Text>
                {item.is_all_in && <Text style={styles.allInBadge}>All-in</Text>}
              </View>
              <Text style={styles.cardsText}>{item.card?.join("  ") ?? "—"}</Text>
              <View style={styles.statsRow}>
                <Text style={styles.stat}>
                  Score {state.evaluated.find((e) => e.player_id === item.id)?.score ?? 0}
                </Text>
                <Text style={styles.stat}>💰 {item.balance}</Text>
              </View>
            </View>
          );
        }}
      />

      <Text style={styles.winnerBanner}>
        {state.payouts.length > 1 ? "🏆 Winners: " : "🏆 Winner: "}
        {state.payouts.map((p) => {
          const player = state.players.find((pl) => pl.id === p.player_id);
          return `${player?.display_name ?? "?"} (+${p.amount})`;
        }).join("  ·  ")}
      </Text>

      <View style={styles.actionRow}>
        <TouchableOpacity style={styles.buttonPrimary} onPress={handlePlayAgain} disabled={busy}>
          {busy ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>🔁 Play Again</Text>}
        </TouchableOpacity>
        <TouchableOpacity
          style={styles.buttonSecondary}
          onPress={() => navigation.navigate("Lobby")}
        >
          <Text style={styles.buttonText}>🏠 Lobby</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: theme.bg, padding: 20 },
  center: { flex: 1, backgroundColor: theme.bg, alignItems: "center", justifyContent: "center" },
  title: {
    fontSize: 26,
    fontWeight: "800",
    color: theme.amber,
    textAlign: "center",
    marginTop: 12,
  },
  playerCard: {
    backgroundColor: theme.card,
    borderWidth: 1,
    borderRadius: 16,
    padding: 14,
    gap: 6,
  },
  winnerCard: { borderColor: theme.amber, borderWidth: 2, backgroundColor: "#3a2e0f" },
  allInBadge: {
    color: "#c084fc",
    fontSize: 11,
    borderWidth: 1,
    borderColor: "#a855f733",
    borderRadius: 999,
    paddingHorizontal: 8,
    paddingVertical: 2,
  },
  playerName: { color: theme.text, fontWeight: "700", fontSize: 15 },
  cardsText: { color: theme.text, fontSize: 14 },
  statsRow: { flexDirection: "row", justifyContent: "space-between" },
  stat: { color: theme.textMuted, fontSize: 12 },
  winnerBanner: { color: theme.amber, textAlign: "center", fontWeight: "700", fontSize: 16, marginBottom: 12 },
  actionRow: { flexDirection: "row", gap: 12, justifyContent: "center", marginBottom: 12 },
  buttonPrimary: {
    backgroundColor: theme.accent,
    paddingVertical: 14,
    paddingHorizontal: 22,
    borderRadius: 16,
  },
  buttonSecondary: {
    backgroundColor: theme.amber,
    paddingVertical: 14,
    paddingHorizontal: 22,
    borderRadius: 16,
  },
  buttonText: { color: "#fff", fontWeight: "700" },
});
