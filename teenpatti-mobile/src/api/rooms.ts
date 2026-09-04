import { apiFetch } from "./client";
import type { RoomState } from "./types";

export function createRoom(bootAmount?: number) {
  return apiFetch<RoomState>("/rooms/create/", {
    method: "POST",
    body: bootAmount !== undefined ? { boot_amount: bootAmount } : undefined,
  });
}

export function joinRoom(roomCode: string) {
  return apiFetch<RoomState>("/rooms/join/", {
    method: "POST",
    body: { room_code: roomCode },
  });
}

export function spectateRoom(roomCode: string) {
  return apiFetch<RoomState>("/rooms/spectate/", {
    method: "POST",
    body: { room_code: roomCode },
  });
}

export function getRoomState(roomCode: string) {
  return apiFetch<RoomState>(`/rooms/${roomCode}/`);
}

export function addBot(roomCode: string) {
  return apiFetch<RoomState>(`/rooms/${roomCode}/add-bot/`, { method: "POST" });
}

export function resetRoom(roomCode: string) {
  return apiFetch<RoomState>(`/rooms/${roomCode}/reset/`, { method: "POST" });
}
