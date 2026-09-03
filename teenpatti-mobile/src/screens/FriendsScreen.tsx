import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import {
  addFriendByCode,
  getMyFriendCode,
  listFriendRequests,
  listFriends,
  respondToFriendRequest,
} from "../api/friends";
import type { Friend, FriendRequestItem } from "../api/types";
import type { RootStackParamList } from "../navigation/types";
import { theme } from "../theme";

type Props = NativeStackScreenProps<RootStackParamList, "Friends">;

export default function FriendsScreen(_props: Props) {
  const [myCode, setMyCode] = useState<string | null>(null);
  const [friends, setFriends] = useState<Friend[]>([]);
  const [requests, setRequests] = useState<FriendRequestItem[]>([]);
  const [codeInput, setCodeInput] = useState("");
  const [busy, setBusy] = useState(false);

  const refetch = useCallback(async () => {
    const [code, friendList, requestList] = await Promise.all([
      getMyFriendCode(),
      listFriends(),
      listFriendRequests(),
    ]);
    setMyCode(code.code);
    setFriends(friendList);
    setRequests(requestList);
  }, []);

  useEffect(() => {
    refetch().catch(() => {});
  }, [refetch]);

  const handleAdd = useCallback(async () => {
    if (!codeInput.trim()) return;
    setBusy(true);
    try {
      await addFriendByCode(codeInput.trim());
      setCodeInput("");
      await refetch();
    } catch (err) {
      Alert.alert("Couldn't add friend", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [codeInput, refetch]);

  const handleRespond = useCallback(
    async (requestId: number, action: "accept" | "decline") => {
      setBusy(true);
      try {
        await respondToFriendRequest(requestId, action);
        await refetch();
      } finally {
        setBusy(false);
      }
    },
    [refetch],
  );

  return (
    <View style={styles.container}>
      <View style={styles.codeBox}>
        <Text style={{ color: theme.textMuted }}>Your friend code</Text>
        <Text style={styles.code}>{myCode ?? "…"}</Text>
      </View>

      <View style={styles.joinRow}>
        <TextInput
          style={[styles.input, { flex: 1 }]}
          placeholder="Enter their friend code"
          placeholderTextColor={theme.textMuted}
          value={codeInput}
          onChangeText={setCodeInput}
          autoCapitalize="none"
        />
        <TouchableOpacity style={styles.buttonSecondary} onPress={handleAdd} disabled={busy}>
          <Text style={styles.buttonText}>Add</Text>
        </TouchableOpacity>
      </View>

      {requests.length > 0 && (
        <View>
          <Text style={styles.sectionTitle}>Pending requests</Text>
          <FlatList
            data={requests}
            keyExtractor={(r) => String(r.id)}
            contentContainerStyle={{ gap: 8 }}
            renderItem={({ item }) => (
              <View style={styles.row}>
                <Text style={{ fontSize: 20 }}>{item.avatar_emoji}</Text>
                <Text style={styles.rowName}>{item.nickname}</Text>
                <TouchableOpacity
                  style={styles.smallButton}
                  onPress={() => handleRespond(item.id, "accept")}
                  disabled={busy}
                >
                  <Text style={styles.buttonText}>Accept</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[styles.smallButton, styles.smallButtonOutline]}
                  onPress={() => handleRespond(item.id, "decline")}
                  disabled={busy}
                >
                  <Text style={styles.buttonText}>Decline</Text>
                </TouchableOpacity>
              </View>
            )}
          />
        </View>
      )}

      <Text style={styles.sectionTitle}>Your friends</Text>
      {friends.length === 0 ? (
        <Text style={{ color: theme.textMuted }}>No friends yet — share your code above.</Text>
      ) : (
        <FlatList
          data={friends}
          keyExtractor={(f) => String(f.user_id)}
          contentContainerStyle={{ gap: 8 }}
          renderItem={({ item }) => (
            <View style={styles.row}>
              <Text style={{ fontSize: 20 }}>{item.avatar_emoji}</Text>
              <Text style={styles.rowName}>{item.nickname}</Text>
            </View>
          )}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: theme.bg, padding: 24, gap: 16 },
  codeBox: {
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    borderRadius: 14,
    padding: 16,
    alignItems: "center",
  },
  code: { color: theme.text, fontSize: 24, fontWeight: "800", letterSpacing: 4, marginTop: 4 },
  input: {
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    borderRadius: 12,
    paddingHorizontal: 16,
    paddingVertical: 12,
    color: theme.text,
  },
  joinRow: { flexDirection: "row", gap: 10 },
  buttonSecondary: {
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    paddingVertical: 12,
    paddingHorizontal: 18,
    borderRadius: 12,
    justifyContent: "center",
  },
  buttonText: { color: theme.text, fontWeight: "700", fontSize: 14 },
  sectionTitle: { color: theme.text, fontWeight: "700", fontSize: 16, marginTop: 8 },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    borderRadius: 12,
    padding: 12,
  },
  rowName: { color: theme.text, fontWeight: "600", flex: 1 },
  smallButton: {
    backgroundColor: theme.accent,
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 10,
  },
  smallButtonOutline: {
    backgroundColor: "transparent",
    borderWidth: 1,
    borderColor: theme.cardBorder,
  },
});
