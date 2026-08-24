#!/usr/bin/env bash
# udev_setup.sh — Install udev rules for Stream Deck and USB relay access
# without needing sudo to run hauntomation.py.
#
# Run once after plugging in the devices:
#   sudo bash udev_setup.sh

set -euo pipefail

RULES_FILE="/etc/udev/rules.d/99-hauntomation.rules"

cat > "$RULES_FILE" << 'EOF'
# Elgato Stream Deck — all models
SUBSYSTEM=="usb", ATTRS{idVendor}=="0fd9", GROUP="plugdev", TAG+="uaccess"

# 4-channel USB HID relay (VID 16c0, PID 05df)
SUBSYSTEM=="usb", ATTRS{idVendor}=="16c0", ATTRS{idProduct}=="05df", MODE="0666", GROUP="plugdev", TAG+="uaccess"
EOF

echo "Wrote $RULES_FILE"

udevadm control --reload-rules
udevadm trigger

echo "udev rules reloaded."
echo ""
echo "If your user is not already in the 'plugdev' group, run:"
echo "  sudo usermod -aG plugdev \$USER"
echo "Then log out and back in."
