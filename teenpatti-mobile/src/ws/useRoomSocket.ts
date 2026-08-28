import { useEffect, useRef } from "react";

const WS_BASE_URL = process.env.EXPO_PUBLIC_WS_BASE_URL ?? "";

/** Mirrors the web client's socket usage in betting_round.html/room.html:
 * connect to the room's channel, and on ANY message (or reconnect after a
 * drop) just refetch — the socket carries no game state itself, it's only
 * a "something changed, go refetch" signal. See home/consumers.py. */
export function useRoomSocket(roomCode: string | null, onEvent: () => void) {
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    if (!roomCode) return;

    let closedByCleanup = false;
    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      socket = new WebSocket(`${WS_BASE_URL}/ws/room/${roomCode}/`);
      socket.onmessage = () => onEventRef.current();
      socket.onclose = () => {
        if (!closedByCleanup) {
          reconnectTimer = setTimeout(connect, 5000);
        }
      };
    };
    connect();

    return () => {
      closedByCleanup = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, [roomCode]);
}
