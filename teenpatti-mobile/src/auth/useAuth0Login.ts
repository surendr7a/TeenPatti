import * as AuthSession from "expo-auth-session";
import * as WebBrowser from "expo-web-browser";
import { useMemo } from "react";

WebBrowser.maybeCompleteAuthSession();

const AUTH0_DOMAIN = process.env.EXPO_PUBLIC_AUTH0_DOMAIN ?? "";
const AUTH0_MOBILE_CLIENT_ID = process.env.EXPO_PUBLIC_AUTH0_MOBILE_CLIENT_ID ?? "";

const discovery = {
  authorizationEndpoint: `https://${AUTH0_DOMAIN}/authorize`,
  tokenEndpoint: `https://${AUTH0_DOMAIN}/oauth/token`,
};

/** Native login via Auth0's hosted login page (PKCE, no client secret on
 * device) — same Auth0 tenant/domain as the web app's server-side flow
 * (see FinalProject/settings.py SOCIAL_AUTH_AUTH0_DOMAIN), but its own
 * "Native" Auth0 application/client id so Auth0 can apply native-app
 * settings. The resulting Auth0 ID token is handed to
 * api/auth.ts#exchangeAuth0Token, which is what actually logs the user
 * into this app (home/api_auth_views.py verifies it and issues our own
 * JWTs) — same Django account as logging in on the web, matched by the
 * Auth0 account. */
export function useAuth0Login() {
  const redirectUri = useMemo(
    () => AuthSession.makeRedirectUri({ scheme: "teenpatti" }),
    [],
  );

  const [request, , promptAsync] = AuthSession.useAuthRequest(
    {
      clientId: AUTH0_MOBILE_CLIENT_ID,
      scopes: ["openid", "profile", "email"],
      redirectUri,
      responseType: AuthSession.ResponseType.Code,
      usePKCE: true,
    },
    discovery,
  );

  /** Runs the login prompt and returns an Auth0 ID token, or null if the
   * user cancelled. Throws on a real failure (network, Auth0 error). */
  const login = async (): Promise<string | null> => {
    if (!request) return null;

    const result = await promptAsync();
    if (result.type !== "success") return null;

    const tokenResponse = await AuthSession.exchangeCodeAsync(
      {
        clientId: AUTH0_MOBILE_CLIENT_ID,
        code: result.params.code,
        redirectUri,
        extraParams: { code_verifier: request.codeVerifier ?? "" },
      },
      discovery,
    );

    if (!tokenResponse.idToken) {
      throw new Error("Auth0 didn't return an id_token");
    }
    return tokenResponse.idToken;
  };

  return { login, ready: !!request };
}
