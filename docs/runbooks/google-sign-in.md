# Turn on "Continue with Google" (#82)

The feature is built and stays hidden until the API has a Google client. It is free.

## 1. Create the client (once, about 10 minutes)

In the [Google Cloud console](https://console.cloud.google.com/), in a project for Edurima:

1. **Google Auth Platform > Branding:** app name `Edurima`, a support email, home page `https://www.edurima.com`, privacy policy `https://www.edurima.com/en/legal/privacy`, authorized domain `edurima.com`.
2. **Audience:** `External`, then **Publish app**. While it is in "Testing", only listed test users can sign in.
3. **Data access:** `openid`, `email` and `profile` only. These need no review by Google.
4. **Clients > Create client:** type `Web application`. Add the redirect addresses, letter for letter:

| Environment | Redirect address |
| --- | --- |
| Local | `http://localhost:8000/auth/google/callback` |
| Staging | `https://staging-api.edurima.com/auth/google/callback` |
| Production | `https://api.edurima.com/auth/google/callback` |

Better: one client for production and another for local and staging, so a leak of the second does not touch production.

## 2. Give the values to the API

The client secret is a password: never in chat, never in git.

- **Local:** `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`, then `docker compose up -d api`.
- **Cluster:** add both keys to the sealed Secret `edurima-api` of the environment (`infra/k8s/platform/sealed-secrets/README.md`), then restart the API.

## 3. Check

`GET /auth/methods` answers `{"google": true}` and the login page shows the button. Sign in with a personal Gmail account.

| You see | Cause |
| --- | --- |
| Google: `redirect_uri_mismatch` | The address in step 1 differs from `GOOGLE_REDIRECT_URI` |
| Google: `access_blocked` or "app not verified" | The app is still in "Testing" (step 1.2) |
| "We couldn't sign you in with Google" | Wrong secret, or Google unreachable: see `google_sign_in_failed` in the API log |

## Turn it off

Remove either value and restart the API. Accounts stay; people without a password set one with "Forgot your password?".
