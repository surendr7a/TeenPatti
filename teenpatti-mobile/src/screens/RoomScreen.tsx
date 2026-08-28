import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Text, TouchableOpacity, View } from "react-native";

import { addBot, getRoomState } from "../api/rooms";
import type { RoomState } from "../api/types";
import type { RootStackParamList } from "../navigation/types";
import { theme } from "../theme";
import { useRoomSocket } from "../ws/useRoomSocket";

type Props = NativeStackScreenProps<RootStackParamList, "Room">;

export default function RoomScreen({ route, navigation }: Props) {
  const { roomCode } = route.params;
  const [state, setState] = useState<RoomState | null>(null);
  const [busy, setBusy] = useState(false);

  const refetch = useCallback(async () => {
    const data = await getRoomState(roomCode);
    setState(data);
    if (data.phase === "betting") {
      navigation.replace("BettingRound", { roomCode });
    } else if (data.phase === "reveal") {
      navigation.replace("FinalReveal", { roomCode });
    }
  }, [roomCode, navigation]);

  useEffect(() => {
    refetch();
  }, [refetch]);

  useRoomSocket(roomCode, refetch);

  const handleAddBot = async () => {
    setBusy(true);
    try {
      await addBot(roomCode);
      await refetch();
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
      <Text style={styles.title}>Room {roomCode}</Text>
      <Text style={styles.subtitle}>
        {state.waiting_for_more_players
          ? `Waiting for players (${state.player_count}/3)…`
          : "Dealing…"}
      </Text>

      <FlatList
        data={state.players}
        keyExtractor={(p) => String(p.id)}
        contentContainerStyle={{ gap: 10, marginVertical: 16 }}
        renderItem={({ item }) => (
          <View style={[styles.playerRow, { borderColor: item.avatar_color }]}>
            <Text style={{ fontSize: 22 }}>{item.avatar_emoji}</Text>
            <Text style={styles.playerName}>{item.display_name}</Text>
            <Text style={styles.playerBalance}>💰 {item.balance}</Text>
          </View>
        )}
      />

      {state.waiting_for_more_players && (
        <TouchableOpacity style={styles.button} onPress={handleAddBot} disabled={busy}>
          {busy ? <ActivityIndicator color={theme.text} /> : <Text style={styles.buttonText}>🤖 Add Bot</Text>}
        </TouchableOpacity>
      )}

      <TouchableOpacity onPress={() => navigation.navigate("Lobby")} style={{ marginTop: 16 }}>
        <Text style={{ color: theme.textMuted, textAlign: "center" }}>Back to Lobby</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: theme.bg, padding: 24 },
  center: { flex: 1, backgroundColor: theme.bg, alignItems: "center", justifyContent: "center" },
  title: { fontSize: 24, fontWeight: "800", color: theme.text, textAlign: "center", marginTop: 12 },
  subtitle: { color: theme.textMuted, textAlign: "center", marginTop: 4 },
  playerRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    backgroundColor: theme.card,
    borderWidth: 1,
    borderRadius: 14,
    padding: 12,
  },
  playerName: { color: theme.text, fontWeight: "600", flex: 1 },
  playerBalance: { color: theme.amber, fontWeight: "600" },
  button: { backgroundColor: theme.accent, paddingVertical: 14, borderRadius: 16, alignItems: "center" },
  buttonText: { color: theme.text, fontWeight: "700", fontSize: 16 },
});
