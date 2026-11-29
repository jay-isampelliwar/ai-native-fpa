#!/usr/bin/env bash
# One-time setup on the EC2 machine: a systemd timer that runs auto-deploy.sh every 2 minutes as ec2-user.
# Run on the machine:  bash ~/ai-native-fpa/backend/deploy/install-auto-deploy.sh

set -euo pipefail

SCRIPT="$HOME/ai-native-fpa/backend/deploy/auto-deploy.sh"

sudo tee /etc/systemd/system/finmate-deploy.service >/dev/null <<EOF
[Unit]
Description=Deploy a new FinMate backend image when main changes
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
User=$USER
ExecStart=/usr/bin/bash $SCRIPT
TimeoutStartSec=900
EOF

sudo tee /etc/systemd/system/finmate-deploy.timer >/dev/null <<'EOF'
[Unit]
Description=Check for a new FinMate backend image every 2 minutes

[Timer]
OnBootSec=2min
OnUnitInactiveSec=2min
RandomizedDelaySec=15s

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now finmate-deploy.timer
systemctl list-timers finmate-deploy.timer --no-pager
