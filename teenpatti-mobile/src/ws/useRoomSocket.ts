import { useEffect, useRef, useState } from "react";

const WS_BASE_URL = process.env.EXPO_PUBLIC_WS_BASE_URL ?? "";

export type RoomSocketEvent = {
  event: string;
  [key: string]: unknown;
};

export type ConnectionStatus = "connecting" | "connected" | "disconnected";

/** Mirrors the web client's socket usage in betting_round.html/room.html:
 * connect to the room's channel, and on ANY message (or reconnect after a
 * drop) call back with the parsed payload. Most events just carry a bare
 * {event: "..."} shape, which callers treat as "something changed, go
 * refetch" (see home/consumers.py) — a few (like "reaction") carry extra
 * fields the caller can act on directly instead of refetching.
 *
 * Returns the current connection status so the screen can show a banner
 * during the 5s reconnect wait instead of silently retrying. */
export function useRoomSocket(
  roomCode: string | null,
  onEvent: (payload: RoomSocketEvent) => void,
): ConnectionStatus {
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;
  const [status, setStatus] = useState<ConnectionStatus>("connecting");

  useEffect(() => {
    if (!roomCode) return;
    setStatus("connecting");

    let closedByCleanup = false;
    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      setStatus("connecting");
      socket = new WebSocket(`${WS_BASE_URL}/ws/room/${roomCode}/`);
      socket.onopen = () => setStatus("connected");
      socket.onmessage = (msg) => {
        try {
          onEventRef.current(JSON.parse(msg.data));
        } catch {
          onEventRef.current({ event: "update" });
        }
      };
      socket.onclose = () => {
        if (!closedByCleanup) {
          setStatus("disconnected");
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

  return status;
}
