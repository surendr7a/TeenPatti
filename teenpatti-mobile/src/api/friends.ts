import { apiFetch } from "./client";
import type { Friend, FriendRequestItem, Invite } from "./types";

export function getMyFriendCode() {
  return apiFetch<{ code: string }>("/friends/code/");
}

export function addFriendByCode(code: string) {
  return apiFetch<void>("/friends/add/", { method: "POST", body: { code } });
}

export function listFriendRequests() {
  return apiFetch<FriendRequestItem[]>("/friends/requests/");
}

export function respondToFriendRequest(requestId: number, action: "accept" | "decline") {
  return apiFetch<{ ok: boolean }>(`/friends/requests/respond/${requestId}/${action}/`, {
    method: "POST",
  });
}

export function listFriends() {
  return apiFetch<Friend[]>("/friends/mine/");
}

export function inviteToRoom(roomCode: string, toUserId: number) {
  return apiFetch<void>(`/rooms/${roomCode}/invite/`, {
    method: "POST",
    body: { to_user_id: toUserId },
  });
}

export function listInvites() {
  return apiFetch<Invite[]>("/invites/");
}

export function acceptInvite(inviteId: number) {
  return apiFetch<{ room_code: string }>(`/invites/accept/${inviteId}/`, { method: "POST" });
}
