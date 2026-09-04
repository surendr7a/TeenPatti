import React from "react";
import { StyleSheet, Text, View } from "react-native";

import type { ConnectionStatus } from "../ws/useRoomSocket";

/** Shown over the room/betting screens while the WebSocket is down —
 * makes the existing silent 5s-retry reconnect visible instead of leaving
 * the player wondering why nothing is updating. */
export default function ConnectionBanner({ status }: { status: ConnectionStatus }) {
  if (status === "connected") return null;

  const label = status === "connecting" ? "🔌 Connecting…" : "⚠️ Connection lost — reconnecting…";

  return (
    <View style={styles.banner}>
      <Text style={styles.text}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  banner: {
    backgroundColor: "rgba(239,68,68,0.15)",
    borderWidth: 1,
    borderColor: "rgba(239,68,68,0.35)",
    borderRadius: 10,
    paddingVertical: 6,
    paddingHorizontal: 12,
    alignItems: "center",
    marginBottom: 8,
  },
  text: { color: "#fca5a5", fontSize: 12, fontWeight: "600" },
});
