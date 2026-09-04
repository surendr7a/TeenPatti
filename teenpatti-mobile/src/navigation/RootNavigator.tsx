import { createNativeStackNavigator } from "@react-navigation/native-stack";
import React from "react";
import { ActivityIndicator, View } from "react-native";

import { useAuth } from "../auth/AuthContext";
import BettingRoundScreen from "../screens/BettingRoundScreen";
import FinalRevealScreen from "../screens/FinalRevealScreen";
import FriendsScreen from "../screens/FriendsScreen";
import HandHistoryScreen from "../screens/HandHistoryScreen";
import LeaderboardScreen from "../screens/LeaderboardScreen";
import LobbyScreen from "../screens/LobbyScreen";
import LoginScreen from "../screens/LoginScreen";
import RoomScreen from "../screens/RoomScreen";
import { theme } from "../theme";
import type { RootStackParamList } from "./types";

const Stack = createNativeStackNavigator<RootStackParamList>();

export default function RootNavigator() {
  const { loading, user } = useAuth();

  if (loading) {
    return (
      <View style={{ flex: 1, backgroundColor: theme.bg, alignItems: "center", justifyContent: "center" }}>
        <ActivityIndicator color={theme.text} />
      </View>
    );
  }

  return (
    <Stack.Navigator
      screenOptions={{
        headerStyle: { backgroundColor: theme.bg },
        headerTintColor: theme.text,
        headerShadowVisible: false,
        contentStyle: { backgroundColor: theme.bg },
      }}
    >
      {!user ? (
        <Stack.Screen name="Login" component={LoginScreen} options={{ headerShown: false }} />
      ) : (
        <>
          <Stack.Screen name="Lobby" component={LobbyScreen} options={{ title: "Teen Patti" }} />
          <Stack.Screen name="Friends" component={FriendsScreen} options={{ title: "Friends" }} />
          <Stack.Screen name="Leaderboard" component={LeaderboardScreen} options={{ title: "Leaderboard" }} />
          <Stack.Screen name="HandHistory" component={HandHistoryScreen} options={{ title: "History" }} />
          <Stack.Screen name="Room" component={RoomScreen} options={{ title: "Room" }} />
          <Stack.Screen
            name="BettingRound"
            component={BettingRoundScreen}
            options={{ title: "Betting Round", headerBackVisible: false }}
          />
          <Stack.Screen
            name="FinalReveal"
            component={FinalRevealScreen}
            options={{ title: "Results", headerBackVisible: false }}
          />
        </>
      )}
    </Stack.Navigator>
  );
}
