#!/usr/bin/env bash
# One-time server setup on Ubuntu 22.04/24.04: Docker + compose plugin + basic firewall.
set -euo pipefail
sudo apt-get update
sudo apt-get install -y ca-certificates curl git ufw
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"
# Only SSH is open; Odoo stays on 127.0.0.1
sudo ufw allow OpenSSH
sudo ufw --force enable
echo "Done. Log out and back in so the docker group applies."
