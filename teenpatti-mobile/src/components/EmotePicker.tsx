import React from "react";
import { StyleSheet, Text, TouchableOpacity, View } from "react-native";

import type { Emote } from "../api/types";
import { theme } from "../theme";

export default function EmotePicker({
  emotes,
  onSend,
  disabled,
}: {
  emotes: Emote[];
  onSend: (emoteId: string) => void;
  disabled?: boolean;
}) {
  if (!emotes.length) return null;
  return (
    <View style={styles.row}>
      {emotes.map((e) => (
        <TouchableOpacity
          key={e.id}
          style={styles.button}
          disabled={disabled}
          onPress={() => onSend(e.id)}
        >
          <Text style={{ fontSize: 18 }}>{e.emoji}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: 8,
    paddingVertical: 8,
  },
  button: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: theme.card,
    borderWidth: 1,
    borderColor: theme.cardBorder,
    alignItems: "center",
    justifyContent: "center",
  },
});
