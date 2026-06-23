#!/usr/bin/env bash
# First-boot provisioning for a greenfield k3s node (Ubuntu 24.04).
# The live demo node was set up by hand; this script documents/reproduces that
# setup as code and only runs if you `terraform apply` into a fresh account.
set -euxo pipefail

# Install k3s (single-node server). --write-kubeconfig-mode 644 lets the ubuntu
# user read the kubeconfig without sudo for convenience.
curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="--write-kubeconfig-mode 644" sh -

# Wait for the API server to come up.
until k3s kubectl get nodes >/dev/null 2>&1; do
  echo "waiting for k3s..."
  sleep 5
done

echo "k3s ready. Apply manifests from the repo's k8s/ directory next."
