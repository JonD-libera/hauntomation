#!/usr/bin/env python3
"""
hauntomation.py — Main entry point.

Reads config.yaml to map Stream Deck buttons to USB relay channels.
Each button can be configured as toggle, momentary, on, off, or all_off.

Usage:
    python hauntomation.py [--config config.yaml]
"""

import argparse
import logging
import signal
import sys
import threading
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, ImageDraw, ImageFont
from StreamDeck.DeviceManager import DeviceManager
from StreamDeck.ImageHelpers import PILHelper

from usb_relay import USBRelay, USBRelayError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Configuration helpers
# ---------------------------------------------------------------------------

def load_config(path: Path) -> dict[str, Any]:
    with open(path) as f:
        return yaml.safe_load(f)


def build_button_map(config: dict) -> dict[int, dict]:
    """Return {key_index: button_config} for quick lookup."""
    return {btn["key"]: btn for btn in config.get("buttons", [])}


# ---------------------------------------------------------------------------
# Image helpers
# ---------------------------------------------------------------------------

def _make_key_image(deck, label: str, rgb: tuple[int, int, int]) -> bytes:
    """Render a solid-color key image with a centred text label."""
    image = PILHelper.create_key_image(deck)
    draw = ImageDraw.Draw(image)
    draw.rectangle([(0, 0), image.size], fill=rgb)

    # Try to use a system font; fall back to the PIL default
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
    except (IOError, OSError):
        font = ImageFont.load_default()

    # Centre the (possibly multi-line) label
    text = label or ""
    try:
        bbox = draw.textbbox((0, 0), text, font=font, align="center")
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    except AttributeError:
        # Older Pillow doesn't have textbbox
        tw, th = draw.textsize(text, font=font)

    w, h = image.size
    draw.text(
        ((w - tw) / 2, (h - th) / 2),
        text,
        font=font,
        fill=(255, 255, 255),
        align="center",
    )

    return PILHelper.to_native_key_format(deck, image)


def update_key_image(deck, key: int, btn_cfg: dict, relay_state: bool) -> None:
    """Render and push the correct image for *key* based on current relay state."""
    if relay_state:
        rgb = tuple(btn_cfg.get("color_on", [255, 120, 0]))
    else:
        rgb = tuple(btn_cfg.get("color_off", [30, 30, 30]))

    label = btn_cfg.get("label", "")
    image = _make_key_image(deck, label, rgb)
    with deck:
        deck.set_key_image(key, image)


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

class Hauntomation:
    def __init__(self, config_path: Path) -> None:
        self._config = load_config(config_path)
        self._button_map = build_button_map(self._config)

        # Connect to relay
        try:
            self._relay = USBRelay()
        except USBRelayError as exc:
            logger.error("Relay: %s", exc)
            sys.exit(1)

        # Relay state cache: channel 1–4 → bool
        self._relay_states: dict[int, bool] = {ch: False for ch in range(1, 5)}
        self._lock = threading.Lock()

        # Connect to Stream Deck
        decks = DeviceManager().enumerate()
        if not decks:
            logger.error("No Stream Deck found. Is it connected?")
            sys.exit(1)

        self._deck = decks[0]
        self._deck.open()
        self._deck.reset()
        self._deck.set_brightness(70)
        logger.info("Stream Deck: %s (%d keys)", self._deck.deck_type(), self._deck.key_count())

        # Render initial button state
        self._refresh_all_keys()

        # Register callback
        self._deck.set_key_callback(self._on_key_change)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def _get_relay_state(self, channel: int) -> bool:
        return self._relay_states.get(channel, False)

    def _refresh_all_keys(self) -> None:
        for key, btn_cfg in self._button_map.items():
            channel = btn_cfg.get("relay")
            state = self._get_relay_state(channel) if channel else False
            update_key_image(self._deck, key, btn_cfg, state)

    def _refresh_key(self, key: int) -> None:
        btn_cfg = self._button_map.get(key)
        if btn_cfg is None:
            return
        channel = btn_cfg.get("relay")
        state = self._get_relay_state(channel) if channel else False
        update_key_image(self._deck, key, btn_cfg, state)

    # ------------------------------------------------------------------
    # Button callback
    # ------------------------------------------------------------------

    def _on_key_change(self, deck, key: int, pressed: bool) -> None:
        btn_cfg = self._button_map.get(key)
        if btn_cfg is None:
            return  # unconfigured key

        action = btn_cfg.get("action", "toggle")
        channel = btn_cfg.get("relay")

        refresh_all = False
        try:
            with self._lock:
                if action == "toggle" and pressed:
                    new_state = self._relay.toggle(channel)
                    self._relay_states[channel] = new_state
                    logger.info("Key %d → relay %d toggled (%s)", key, channel, "ON" if new_state else "OFF")

                elif action == "momentary":
                    if pressed:
                        self._relay.on(channel)
                        self._relay_states[channel] = True
                        logger.info("Key %d → relay %d momentary ON", key, channel)
                    else:
                        self._relay.off(channel)
                        self._relay_states[channel] = False
                        logger.info("Key %d → relay %d momentary OFF", key, channel)

                elif action == "on" and pressed:
                    self._relay.on(channel)
                    self._relay_states[channel] = True
                    logger.info("Key %d → relay %d ON", key, channel)

                elif action == "off" and pressed:
                    self._relay.off(channel)
                    self._relay_states[channel] = False
                    logger.info("Key %d → relay %d OFF", key, channel)

                elif action == "all_off" and pressed:
                    self._relay.all_off()
                    for ch in self._relay_states:
                        self._relay_states[ch] = False
                    logger.info("Key %d → ALL relays OFF", key)
                    refresh_all = True

        except USBRelayError as exc:
            logger.error("Relay error on key %d: %s", key, exc)
            return

        # Render outside the lock to avoid holding it while calling into the
        # Stream Deck library (which uses its own internal lock).
        if refresh_all:
            self._refresh_all_keys()
        else:
            self._refresh_key(key)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Block until interrupted."""
        logger.info("Hauntomation running. Press Ctrl-C to quit.")

        stop_event = threading.Event()

        def _shutdown(signum, frame):  # noqa: ANN001
            logger.info("Shutting down…")
            self._relay.all_off()
            self._deck.reset()
            self._deck.close()
            stop_event.set()

        signal.signal(signal.SIGINT, _shutdown)
        signal.signal(signal.SIGTERM, _shutdown)

        # Block here until a shutdown signal arrives.
        stop_event.wait()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Hauntomation: Stream Deck ↔ USB relay controller")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).parent / "config.yaml",
        help="Path to YAML config file (default: config.yaml next to this script)",
    )
    args = parser.parse_args()

    if not args.config.exists():
        logger.error("Config file not found: %s", args.config)
        sys.exit(1)

    app = Hauntomation(args.config)
    app.run()


if __name__ == "__main__":
    main()
