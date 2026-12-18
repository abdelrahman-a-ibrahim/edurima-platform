#!/usr/bin/env bash
# launch-a1-retry.sh: create the production k3s VM on Oracle Cloud, retrying
# until Ampere A1 capacity frees up in the home region.
#
# Why: the home region (me-jeddah-1) has one availability domain and A1
# capacity is often full ("Out of host capacity"). The console only tries
# once; this script keeps trying at a polite interval and stops on success.
#
# Safety:
# - Never exceeds the Always Free A1 allowance: it refuses to run if any
#   non-terminated A1 instance already exists in the compartment.
# - Idempotent: exits 0 if an instance with the same name already exists.
# - Uploads only the PUBLIC SSH key (*.pub). The private key never leaves
#   this machine.
# - Stops on any error that is not a capacity or throttling error, so a
#   wrong setting never loops forever.
#
# Usage:  infra/oci/scripts/launch-a1-retry.sh
# Needs:  OCI CLI configured (`oci setup config`), see infra/oci/README.md.
# Stop:   Ctrl+C at any time; nothing is left half-made.
set -euo pipefail

# ---------------------------------------------------------------------------
# Settings. Every value can be overridden from the environment.
# ---------------------------------------------------------------------------
NAME="${NAME:-edurima-k3s-1}"
SHAPE="VM.Standard.A1.Flex"
OCPUS="${OCPUS:-2}"
MEMORY_GB="${MEMORY_GB:-12}"
SUBNET_NAME="${SUBNET_NAME:-edurima-public-subnet}"
SSH_PUBKEY="${SSH_PUBKEY:-$HOME/.ssh/edurima_oracle.pub}"
INTERVAL="${INTERVAL:-300}"        # seconds between attempts
OCI_CONFIG="${OCI_CONFIG:-$HOME/.oci/config}"

# Print a timestamped line so the log shows how long it took.
log() { printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

# Show a macOS notification when available; harmless elsewhere.
notify() { command -v osascript >/dev/null && osascript -e "display notification \"$1\" with title \"Edurima OCI\"" || true; }

# ---------------------------------------------------------------------------
# Pre-flight checks: tools, config and the public key.
# ---------------------------------------------------------------------------
command -v oci >/dev/null || { echo "OCI CLI missing: brew install oci-cli"; exit 1; }
[[ -f "$OCI_CONFIG" ]] || { echo "No $OCI_CONFIG: run 'oci setup config' first"; exit 1; }
[[ "$SSH_PUBKEY" == *.pub && -f "$SSH_PUBKEY" ]] || { echo "Public key not found: $SSH_PUBKEY"; exit 1; }

# The root compartment id equals the tenancy id in the CLI config.
COMPARTMENT_ID="${COMPARTMENT_ID:-$(awk -F= '/^tenancy[[:space:]]*=/{gsub(/[[:space:]]/,"",$2); print $2; exit}' "$OCI_CONFIG")}"
[[ -n "$COMPARTMENT_ID" ]] || { echo "Could not read tenancy from $OCI_CONFIG"; exit 1; }

# ---------------------------------------------------------------------------
# Stop early if the VM exists, or if any A1 VM would push us past the free
# allowance (2 OCPU / 12 GB in total).
# ---------------------------------------------------------------------------
EXISTING=$(oci compute instance list --compartment-id "$COMPARTMENT_ID" --all \
  --query "data[?\"lifecycle-state\"!='TERMINATED' && \"lifecycle-state\"!='TERMINATING']" --output json)
if [[ $(jq --arg n "$NAME" '[.[]? | select(."display-name"==$n)] | length' <<<"${EXISTING:-[]}") -gt 0 ]]; then
  log "Instance '$NAME' already exists. Nothing to do."; exit 0
fi
if [[ $(jq --arg s "$SHAPE" '[.[]? | select(.shape==$s)] | length' <<<"${EXISTING:-[]}") -gt 0 ]]; then
  log "Another $SHAPE instance exists. Refusing, to stay inside the Always Free allowance."; exit 1
fi

# ---------------------------------------------------------------------------
# Look up the availability domain, the subnet and the newest Ubuntu image.
# ---------------------------------------------------------------------------
AD=$(oci iam availability-domain list --compartment-id "$COMPARTMENT_ID" --query 'data[0].name' --raw-output)

SUBNET_ID=$(oci network subnet list --compartment-id "$COMPARTMENT_ID" --all \
  --query "data[?\"display-name\"=='$SUBNET_NAME'].id | [0]" --raw-output 2>/dev/null || true)
if [[ -z "$SUBNET_ID" || "$SUBNET_ID" == "null" ]]; then
  echo "Subnet '$SUBNET_NAME' not found. Create it first (see infra/oci/README.md)."; exit 1
fi

IMAGE_ID=$(oci compute image list --compartment-id "$COMPARTMENT_ID" \
  --operating-system "Canonical Ubuntu" --operating-system-version "24.04" \
  --shape "$SHAPE" --sort-by TIMECREATED --sort-order DESC --limit 1 \
  --query 'data[0].id' --raw-output)

log "AD=$AD  subnet=$SUBNET_NAME  shape=$SHAPE ${OCPUS} OCPU / ${MEMORY_GB} GB"
log "Image: $IMAGE_ID"

# ---------------------------------------------------------------------------
# Retry loop. Capacity and throttling errors wait and retry; anything else
# stops the script with the error shown.
# ---------------------------------------------------------------------------
attempt=0
while true; do
  attempt=$((attempt + 1))
  log "Attempt $attempt..."
  if OUT=$(oci compute instance launch \
      --availability-domain "$AD" \
      --compartment-id "$COMPARTMENT_ID" \
      --display-name "$NAME" \
      --shape "$SHAPE" \
      --shape-config "{\"ocpus\": $OCPUS, \"memoryInGBs\": $MEMORY_GB}" \
      --image-id "$IMAGE_ID" \
      --subnet-id "$SUBNET_ID" \
      --assign-public-ip true \
      --is-pv-encryption-in-transit-enabled true \
      --ssh-authorized-keys-file "$SSH_PUBKEY" 2>&1); then
    log "Created. Check the console for state Running and the public IP."
    jq -r '.data | "id=\(.id)  state=\(."lifecycle-state")"' <<<"$OUT" 2>/dev/null || true
    notify "edurima-k3s-1 created"
    exit 0
  fi

  # Capacity or server-side errors: wait the normal interval.
  if grep -qiE 'out of (host )?capacity|InternalError|"status": 5[0-9][0-9]' <<<"$OUT"; then
    wait=$INTERVAL
    log "No capacity yet. Next try in ${wait}s."
  # Throttled: back off longer so we stay polite to the API.
  elif grep -qiE 'TooManyRequests|"status": 429' <<<"$OUT"; then
    wait=$((INTERVAL * 2))
    log "Throttled. Next try in ${wait}s."
  # Anything else is a real mistake (auth, limits, bad id): stop.
  else
    log "Stopped on an unexpected error:"; echo "$OUT"; exit 1
  fi
  # Add up to 30 s of jitter so retries do not land on round minutes.
  sleep $((wait + RANDOM % 30))
done
