# `infra/oci`

## Purpose
Oracle Cloud (OCI) helpers for the production server. Terraform for the VCN and the VM (#49, #50) will live here too; until then this folder holds the one script we need to get the VM at all.

## Layout
```
infra/oci/
└── scripts/
    └── launch-a1-retry.sh   Create edurima-k3s-1, retrying until A1 capacity frees up
```

## `launch-a1-retry.sh`
The home region (`me-jeddah-1`) has one availability domain and Ampere A1 capacity is often full. The console answers `Out of capacity for shape VM.Standard.A1.Flex` and tries only once. This script retries every 5 minutes (plus jitter) until the launch succeeds.

What it creates: `edurima-k3s-1`, `VM.Standard.A1.Flex` with 2 OCPU / 12 GB, newest Ubuntu 24.04 image, default boot volume, ephemeral public IP, in-transit encryption on, SSH key `~/.ssh/edurima_oracle.pub`.

Safety rails:
- Refuses to run if any other A1 instance exists, so the total never passes the Always Free allowance.
- Exits cleanly if `edurima-k3s-1` already exists.
- Stops on any error that is not capacity (5xx) or throttling (429).
- Uploads only the `.pub` key.

### One-time setup
1. `brew install oci-cli`
2. `oci setup config`: accept the defaults, paste your user OCID and tenancy OCID (Console > Profile > User settings / Tenancy), region `me-jeddah-1`, and let it generate an API key in `~/.oci/`.
3. Console > Profile > User settings > Tokens and keys > API keys > Add API key > Paste the contents of `~/.oci/oci_api_key_public.pem`.
4. Check: `oci iam region list` prints a table.
5. The subnet `edurima-public-subnet` must exist. If the console launch did not create it: Networking > Virtual cloud networks > Start VCN Wizard > "Create VCN with Internet Connectivity", VCN name `edurima-vcn`, then rename the public subnet to `edurima-public-subnet`.

The private API key (`~/.oci/oci_api_key.pem`) and the SSH private key never leave this machine and are never committed.

### Run
```bash
caffeinate -i infra/oci/scripts/launch-a1-retry.sh
```
`caffeinate` keeps the Mac awake. Stop with Ctrl+C. Overrides: `INTERVAL=600`, `OCPUS=1 MEMORY_GB=6`, `NAME=...`.

## How to test
`bash -n infra/oci/scripts/launch-a1-retry.sh` checks syntax. A real run is the only full test; it is safe to repeat because of the rails above.
