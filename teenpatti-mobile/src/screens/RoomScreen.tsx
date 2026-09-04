import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Text, TouchableOpacity, View } from "react-native";

import { listEmotes, sendReaction } from "../api/betting";
import { inviteToRoom } from "../api/friends";
import { addBot, getRoomState } from "../api/rooms";
import type { Emote, RoomState } from "../api/types";
import ConnectionBanner from "../components/ConnectionBanner";
import EmotePicker from "../components/EmotePicker";
import ReactionToast, { ReactionToastData } from "../components/ReactionToast";
import type { RootStackParamList } from "../navigation/types";
import { theme } from "../theme";
import { useRoomSocket, RoomSocketEvent } from "../ws/useRoomSocket";

type Props = NativeStackScreenProps<RootStackParamList, "Room">;

export default function RoomScreen({ route, navigation }: Props) {
  const { roomCode } = route.params;
  const [state, setState] = useState<RoomState | null>(null);
  const [busy, setBusy] = useState(false);
  const [emotes, setEmotes] = useState<Emote[]>([]);
  const [reaction, setReaction] = useState<ReactionToastData | null>(null);
  const stateRef = useRef<RoomState | null>(null);
  stateRef.current = state;

  useEffect(() => {
    listEmotes().then(setEmotes).catch(() => {});
  }, []);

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

  const handleSocketEvent = useCallback((payload: RoomSocketEvent) => {
    if (payload.event === "reaction") {
      const player = stateRef.current?.players.find((p) => p.id === payload.player_id);
      const emote = emotes.find((e) => e.id === payload.emote_id);
      setReaction({
        name: player?.display_name ?? "?",
        emoji: emote?.emoji ?? "",
        key: Date.now(),
      });
      return;
    }
    refetch();
  }, [refetch, emotes]);

  const connectionStatus = useRoomSocket(roomCode, handleSocketEvent);

  const handleAddBot = async () => {
    setBusy(true);
    try {
      await addBot(roomCode);
      await refetch();
    } finally {
      setBusy(false);
    }
  };

  const handleInvite = async (toUserId: number) => {
    setBusy(true);
    try {
      await inviteToRoom(roomCode, toUserId);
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

  const seatedPlayers = state.players.filter((p) => !p.is_spectator);
  const spectators = state.players.filter((p) => p.is_spectator);

  return (
    <View style={styles.container}>
      <ReactionToast data={reaction} />
      <ConnectionBanner status={connectionStatus} />
      <Text style={styles.title}>Room {roomCode}</Text>
      <Text style={styles.subtitle}>
        {state.waiting_for_more_players
          ? `Waiting for players (${state.player_count}/3)…`
          : "Dealing…"}
      </Text>

      <FlatList
        data={seatedPlayers}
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

      {spectators.length > 0 && (
        <View style={{ gap: 6, marginBottom: 12 }}>
          <Text style={{ color: theme.textMuted, fontSize: 12 }}>👁 Spectating</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
            {spectators.map((s) => (
              <View key={s.id} style={styles.spectatorChip}>
                <Text>{s.avatar_emoji}</Text>
                <Text style={{ color: theme.textMuted, fontSize: 12 }}>{s.display_name}</Text>
              </View>
            ))}
          </View>
        </View>
      )}

      <EmotePicker emotes={emotes} onSend={(emoteId) => sendReaction(roomCode, emoteId)} />

      {state.waiting_for_more_players && (
        <TouchableOpacity style={styles.button} onPress={handleAddBot} disabled={busy}>
          {busy ? <ActivityIndicator color={theme.text} /> : <Text style={styles.buttonText}>🤖 Add Bot</Text>}
        </TouchableOpacity>
      )}

      {state.invitable_friends.length > 0 && (
        <View style={{ gap: 8, marginTop: 16 }}>
          <Text style={{ color: theme.text, fontWeight: "700", textAlign: "center" }}>
            Invite a friend
          </Text>
          {state.invitable_friends.map((f) => (
            <View key={f.user_id} style={styles.playerRow}>
              <Text style={{ fontSize: 20 }}>{f.avatar_emoji}</Text>
              <Text style={styles.playerName}>{f.nickname}</Text>
              <TouchableOpacity
                style={styles.buttonSecondary}
                onPress={() => handleInvite(f.user_id)}
                disabled={busy}
              >
                <Text style={styles.buttonText}>Invite</Text>
              </TouchableOpacity>
            </View>
          ))}
        </View>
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
  spectatorChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    borderRadius: 999,
    paddingVertical: 4,
    paddingHorizontal: 10,
  },
  button: { backgroundColor: theme.accent, paddingVertical: 14, borderRadius: 16, alignItems: "center" },
  buttonSecondary: {
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 10,
  },
  buttonText: { color: theme.text, fontWeight: "700", fontSize: 16 },
});
