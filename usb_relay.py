"""
USB HID Relay driver for the 4-channel 5V USB Relay Module (SKU: 101-70-118).

The module exposes itself as a USB HID device (VID=0x16C0, PID=0x05DF) and
accepts two-byte feature reports to toggle individual relay channels:

    [0xFF, N]  — turn relay channel N ON  (N = 1–4)
    [0xFD, N]  — turn relay channel N OFF (N = 1–4)
    [0xFE]     — turn ALL relay channels ON
    [0xFC]     — turn ALL relay channels OFF

The current state of all channels can be read back via a feature report.
"""

import atexit
import logging

import hid

logger = logging.getLogger(__name__)

# Default USB vendor/product IDs for this relay module family
_DEFAULT_VID = 0x16C0
_DEFAULT_PID = 0x05DF

NUM_CHANNELS = 4


class USBRelayError(Exception):
    """Raised when communication with the relay module fails."""


class USBRelay:
    """Driver for the 4-channel 5V USB HID relay module (SKU 101-70-118)."""

    def __init__(self, vid: int = _DEFAULT_VID, pid: int = _DEFAULT_PID) -> None:
        self._device = hid.device()
        try:
            self._device.open(vid, pid)
        except OSError as exc:
            raise USBRelayError(
                f"Could not open USB relay (VID=0x{vid:04X}, PID=0x{pid:04X}). "
                "Check that the device is connected and udev rules are set up."
            ) from exc
        self._device.set_nonblocking(1)
        atexit.register(self.close)
        logger.info(
            "Connected to relay: %s %s",
            self._device.get_manufacturer_string(),
            self._device.get_product_string(),
        )

    def close(self) -> None:
        """Close the HID device handle."""
        try:
            self._device.close()
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _send(self, payload: list[int]) -> None:
        """Send a HID feature report.  The 0x00 report-ID prefix is required by
        the hidapi Python binding for devices that have only report ID 0."""
        try:
            self._device.send_feature_report([0x00] + payload)
        except OSError as exc:
            raise USBRelayError("Failed to send command to relay module.") from exc

    @staticmethod
    def _validate_channel(channel: int) -> None:
        if not (1 <= channel <= NUM_CHANNELS):
            raise ValueError(
                f"Channel must be between 1 and {NUM_CHANNELS}, got {channel}."
            )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def on(self, channel: int) -> None:
        """Turn ON a single relay channel (1–4)."""
        self._validate_channel(channel)
        self._send([0xFF, channel])
        logger.debug("Relay channel %d → ON", channel)

    def off(self, channel: int) -> None:
        """Turn OFF a single relay channel (1–4)."""
        self._validate_channel(channel)
        self._send([0xFD, channel])
        logger.debug("Relay channel %d → OFF", channel)

    def toggle(self, channel: int) -> bool:
        """Toggle a relay channel and return the new state (True = ON)."""
        states = self.get_states()
        currently_on = states[channel - 1]
        if currently_on:
            self.off(channel)
        else:
            self.on(channel)
        return not currently_on

    def all_on(self) -> None:
        """Turn ALL relay channels ON."""
        self._send([0xFE])
        logger.debug("All relay channels → ON")

    def all_off(self) -> None:
        """Turn ALL relay channels OFF."""
        self._send([0xFC])
        logger.debug("All relay channels → OFF")

    def get_states(self) -> list[bool]:
        """Return the current state of all channels as a list of booleans.

        Index 0 → channel 1, index 1 → channel 2, etc.
        True means the relay is energised (ON).
        """
        try:
            report = self._device.get_feature_report(0, 8)
        except OSError as exc:
            raise USBRelayError("Failed to read relay state.") from exc
        status_byte = report[7]
        return [bool((status_byte >> i) & 1) for i in range(NUM_CHANNELS)]

    def __enter__(self) -> "USBRelay":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
