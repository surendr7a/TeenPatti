import { apiFetch } from "./client";
import type { Avatar, Me, PlayerProfile } from "./types";

export function exchangeAuth0Token(idToken: string) {
  return apiFetch<{ access: string; refresh: string; user: Me }>(
    "/auth/auth0-token/",
    { method: "POST", body: { id_token: idToken }, anonymous: true },
  );
}

export function me() {
  return apiFetch<Me>("/auth/me/");
}

export function listAvatars() {
  return apiFetch<Avatar[]>("/avatars/", { anonymous: true });
}

export function listProfiles() {
  return apiFetch<PlayerProfile[]>("/profiles/");
}

export function createProfile(nickname: string, avatarModelId: string) {
  return apiFetch<PlayerProfile>("/profiles/", {
    method: "POST",
    body: { nickname, avatar_model_id: avatarModelId },
  });
}

export function setActiveProfile(profileId: number) {
  return apiFetch<{ ok: true; active_profile: PlayerProfile }>("/profiles/set-active/", {
    method: "POST",
    body: { profile_id: profileId },
  });
}
