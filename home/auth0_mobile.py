"""Auth0 backend variant for the mobile app's native login.

The web app authenticates via the server-side OAuth redirect flow
(social_core.backends.auth0.Auth0OAuth2, see home/views.py auth_login/
auth_callback). The mobile app instead gets an Auth0 ID token directly on
the device (via expo-auth-session) and POSTs it to
home.api_auth_views.auth0_token_api, which uses this class to verify it.

The only difference from the stock backend is which Auth0 application's
client ID is accepted as the token's audience — everything else (JWKS
fetch, signature verification, and the pipeline that finds-or-creates the
Django User) is inherited unchanged, so a person who has logged in on the
web lands on the exact same account when they log in on mobile.
"""

import jwt

from social_core.backends.auth0 import Auth0OAuth2


class MobileAuth0OAuth2(Auth0OAuth2):

    def get_user_details(self, response):
        id_token = response.get("id_token")
        jwks = self.get_json(self.api_path(".well-known/jwks.json"))
        issuer = self.api_path()
        # Accept either the web or the mobile Auth0 application's client id
        # as a valid audience, since both issue tokens from the same tenant.
        audience = [
            key for key in (self.setting("KEY"), self.setting("MOBILE_KEY"))
            if key
        ]

        try:
            keys = jwt.PyJWKSet.from_dict(jwks).keys
        except jwt.PyJWKSetError:
            keys = [jwt.PyJWK.from_dict(jwks, "RS256")]

        signature_error = None
        for key in keys:
            try:
                payload = jwt.decode(
                    id_token,
                    key.key,
                    algorithms=["RS256"],
                    audience=audience,
                    issuer=issuer,
                )
            except (jwt.InvalidSignatureError, jwt.InvalidAlgorithmError) as ex:
                signature_error = ex
            else:
                break
        else:
            assert signature_error is not None
            raise signature_error

        fullname, first_name, last_name = self.get_user_names(payload["name"])
        return {
            "username": payload["nickname"],
            "email": payload["email"],
            "email_verified": payload.get("email_verified", False),
            "fullname": fullname,
            "first_name": first_name,
            "last_name": last_name,
            "picture": payload["picture"],
            "user_id": payload["sub"],
        }
