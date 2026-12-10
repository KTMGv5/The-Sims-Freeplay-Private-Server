#!/usr/bin/env bash
# Install The Sims FreePlay v5.26.1 Private Server as a 24/7 systemd service
# so it keeps running in the background after you close the terminal or reboot.
#
# Usage: sudo ./install_service.sh [LAN_IP]
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: Please run with sudo: sudo $0 $*" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAN_IP="${1:-}"
EXEC_LINE="$SCRIPT_DIR/start.sh"
if [ -n "$LAN_IP" ]; then
  EXEC_LINE="$SCRIPT_DIR/start.sh $LAN_IP"
fi

cat > /etc/systemd/system/sfp-server.service <<EOF
[Unit]
Description=The Sims FreePlay v5.26.1 Private Server (HTTP/HTTPS/DNS + Admin & VPN Portal)
After=network-online.target NetworkManager-wait-online.service systemd-networkd-wait-online.service strongswan-starter.service xl2tpd.service
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$SCRIPT_DIR
ExecStart=$EXEC_LINE
LimitNOFILE=65536
Restart=always
RestartSec=3
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable sfp-server.service
systemctl restart sfp-server.service
sleep 1

echo "================================================================"
echo "  sfp-server.service : $(systemctl is-active sfp-server.service || true)"
echo "  View live logs     : sudo journalctl -u sfp-server -f"
echo "  Stop / Restart     : sudo systemctl restart sfp-server"
echo "================================================================"
