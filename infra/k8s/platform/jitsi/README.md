# Jitsi Meet (#173)

The video rooms for live lectures, self-hosted at `https://meet.edurima.com`.

## Purpose

Run the live lectures of every cohort on our own server. Nobody joins a room
without a token from the Edurima API. The API gives a token only to an
enrolled student or to staff.

## Features

- **Jitsi Meet `stable-11653`** (chart `jitsi-meet` 3.17.0 from
  jitsi-contrib). The chart runs four components:
  - `web`: the browser app and nginx. Reached through the Traefik Ingress.
  - `prosody`: the XMPP signalling server. It checks the token.
  - `jicofo`: the conference focus. It assigns each room to a videobridge.
  - `jvb`: the videobridge. It forwards audio and video.
- **Images pinned by digest** (`tag@sha256`), multi-arch (amd64 and arm64).
- **Token-only access:**
  - `AUTH_TYPE=jwt` and `ENABLE_GUESTS=false`. Prosody has no anonymous
    (guest) host.
  - `JWT_ALLOW_EMPTY=0`: a connection without a token is refused.
  - Prosody checks the issuer (`edurima`), the audience (`jitsi`) and the
    HS256 signature with `JWT_APP_SECRET`.
- **Moderators from the token only:** `mod_token_affiliation` makes a user
  with `context.user.moderator: true` a room owner (staff). Every other user
  joins as a member. `ENABLE_AUTO_OWNER=false`: joining first gives no
  rights.
- **Attendance** (#302): the `event_sync` Prosody plugin (`attendance/`,
  vendored) tells the API who joined and left, inside the cluster, with the
  `JITSI_WEBHOOK_SECRET` token. It retries for a minute while the API
  restarts. Without that secret lectures still work, but attendance stays
  empty.
- **Metrics** (#302): Prometheus reads the videobridge's own `/metrics`.
  Alerts `VideobridgeDown`, `VideobridgeOverloaded` and
  `VideobridgePacketLoss` are in `../monitoring/`.
- **No data leaves the server:** recording, live streaming, transcription,
  calendar and Gravatar are off. There is no welcome page where anybody could
  type a room name.
- **Restricted pods:** the namespace enforces Pod Security `restricted`. Each
  component runs as UID 1000 with no capabilities and a read-only root
  filesystem.
- **No chart-generated passwords:** every component reads one Secret,
  `jitsi-secrets`, sealed in git. The chart would otherwise create random
  passwords on each render, and Argo CD would show the app out of sync
  forever.

## How a student joins

1. The student opens a lecture on www.edurima.com.
2. The API checks the enrollment and mints a JWT
   (`apps/api/src/edurima/modules/cohorts/live.py`). Claims: `iss`, `aud`,
   `sub` (`meet.edurima.com`), `room`, `exp`, and `context.user` with
   `moderator` set for staff.
3. The browser opens `https://meet.edurima.com/<room>?jwt=<token>`.
4. Signalling goes over a WebSocket to Prosody through the Ingress.
5. Media goes over UDP port 10000 straight to JVB on the node.

## Public interface

| What | Where |
|---|---|
| Web app and signalling (HTTPS, WebSocket) | `https://meet.edurima.com`, Ingress `jitsi-web`, certificate `jitsi-web-tls` from cert-manager |
| Media (RTP over UDP) | node address, UDP port 10000, Service `jitsi-jvb` (type LoadBalancer, k3s ServiceLB) |

## Connections

- **Edurima API:** signs the tokens with `JITSI_APP_SECRET`. It must hold the
  same value as `JWT_APP_SECRET` here.
- **cert-manager:** issues the TLS certificate (ClusterIssuer `letsencrypt`).
- **STUN:** JVB finds its public address through
  `meet-jit-si-turnrelay.jitsi.net:443`, until we pin `jvb.publicIPs`.

## Data

Jitsi stores nothing. Rooms exist only while people are in them. There is no
recording on the server; instructors record locally
(see [`docs/runbooks/live-session.md`](../../../../docs/runbooks/live-session.md)).

## Configuration

| File | What |
|---|---|
| `values.yaml` | Chart values: auth, images, resources, JVB Service, Ingress |
| `namespace.yaml` | Namespace `jitsi`, Pod Security `restricted` |
| `jitsi-secrets.sealed.yaml` | Sealed Secret (the owner creates it, below) |
| `attendance/` | Prosody plugin and its config, packed into a ConfigMap by Kustomize |
| `staging/` | Differences for the on-demand staging Jitsi |
| `../../../argocd/on-demand/jitsi-staging.yaml` | Its Argo CD Application, started by hand |
| `../../../argocd/apps/jitsi.yaml` | Argo CD Application, wave 2 |

### Owner steps before the first lecture

These steps need the owner. Secrets are never pasted in chat or committed in
plain text.

1. **Create the Secret file** `.secrets/jitsi-secrets.env` (git-ignored):

   ```sh
   JWT_APP_SECRET=<the API's JITSI_APP_SECRET value>
   JITSI_WEBHOOK_SECRET=<the API's JITSI_WEBHOOK_SECRET value>
   JICOFO_AUTH_PASSWORD=<output of: openssl rand -hex 24>
   JVB_AUTH_USER=jvb
   JVB_AUTH_PASSWORD=<output of: openssl rand -hex 24>
   ```

2. **Seal it and commit the sealed file:**

   ```sh
   make seal NS=jitsi NAME=jitsi-secrets ENV=.secrets/jitsi-secrets.env \
     OUT=infra/k8s/platform/jitsi/jitsi-secrets.sealed.yaml
   ```

   Until this file exists, the Jitsi pods wait in
   `CreateContainerConfigError` and Argo CD shows the app Progressing.

3. **DNS:** add `meet.edurima.com` as an A record to the server address in
   Cloudflare, **DNS only (grey cloud)**. The Cloudflare proxy and Tunnel
   carry HTTP, not the UDP media.

4. **Firewall:** allow inbound **UDP 10000** from anywhere, in the Oracle
   security list (or the provider's firewall) and on the host firewall.

5. **Pin the public address** (after the server exists, #50): set
   `jvb.publicIPs: ["<server public IP>"]` in `values.yaml`. Then JVB no
   longer depends on an outside STUN server.

6. **Test with two devices** on different networks (for example Wi-Fi and
   mobile data): open a lecture as staff and as a student.

## Scaling

- One JVB with a 1 GiB heap carries one cohort of about 30 participants on a
  small node. CPU and outbound bandwidth run out first, not memory.
- **More rooms at once:** raise `jvb.replicaCount` (or enable
  `jvb.autoscaling`) with `jvb.portRangeSize` equal to the replica count.
  Each bridge then gets its own UDP port: 10000, 10001, and so on. Open the
  whole range in the firewall.
- **Big audiences** (hundreds): move JVB to dedicated nodes with
  `useHostNetwork`, and add a TURN server (`coturn.enabled`) for students
  behind strict firewalls.
- Staging has its own instance, started only for a test (below).

## Staging

Staging and production never trust each other's tokens (#301). Staging signs
with its own issuer (`edurima-staging`) and its own `JITSI_APP_SECRET`, for its
own address. Production Prosody refuses such a token whatever room it names,
and the staging API refuses to start with the production issuer.

The node has no room for a second Jitsi all day, so the staging one runs on
demand. **Join** in staging works only while it runs.

```sh
kubectl apply -f infra/argocd/on-demand/jitsi-staging.yaml    # start
kubectl delete -f infra/argocd/on-demand/jitsi-staging.yaml   # stop, removes the pods
```

Owner steps before the first test:

1. Create `.secrets/jitsi-staging-secrets.env` with the same keys as in the
   production steps above. `JWT_APP_SECRET` and `JITSI_WEBHOOK_SECRET` are the
   **staging** API's `JITSI_APP_SECRET` and `JITSI_WEBHOOK_SECRET`. Never
   reuse a production value.
2. Seal it and commit the sealed file:

   ```sh
   make seal NS=jitsi-staging NAME=jitsi-secrets ENV=.secrets/jitsi-staging-secrets.env \
     OUT=infra/k8s/platform/jitsi/staging/jitsi-secrets.sealed.yaml
   ```

3. Add the DNS A record `meet-staging.edurima.com`, **DNS only (grey cloud)**.
4. Allow inbound **UDP 10001** in the firewall.

## Security

- Token-only rooms, no guests, moderators only from the token (above).
- Prosody rate limits client logins and sessions
  (`PROSODY_ENABLE_RATE_LIMITS`).
- `JWT_APP_SECRET` is the one key that opens every production room. Only the
  prod API holds it as well; never reuse it in staging. Rotate both copies in
  the same change.
- Prosody and Jicofo have no outside exposure: only `web` (through the
  Ingress) and JVB's UDP port are reachable.

### Network policies

`network-policies.yaml` (#299) denies every incoming connection, then allows:
traffic between Jitsi pods, Traefik to the web pod's http port, UDP 10000 to
the JVB from anywhere (media), and Prometheus from `monitoring`. Prosody,
Jicofo and the JVB control ports are not reachable from other namespaces.
Egress stays open (media to students, STUN).

## Not yet

- Load test with 10 to 20 participants for 1 hour on the real server (#302).
- Two-device test from mobile data (#302, owner step 6).

## Tests

- **CI render** (`.github/workflows/infra.yml`): the chart is rendered with
  these values and checked with kubeconform.
- **Root test** (`infra/argocd/tests/root-test.sh`, section 5f):
  - a plain Secret stands in for the sealed one;
  - the `jitsi` Application must be Synced and Healthy, which needs JVB and
    Jicofo logged in to Prosody;
  - Prosody's generated config must require a token with the Edurima app id
    and secret, refuse empty tokens, have no guest host, and load
    `token_affiliation`;
  - the JVB Service must expose UDP 10000;
  - Prosody accepts a production token and refuses the staging issuer and
    foreign keys (#301);
  - a client joins and leaves a room, and the attendance events arrive with
    the user id and the webhook secret (#302).
