# hauntomation

Hauntomation was built to make use of a Stream Deck and a 4-channel 5V USB Relay Module (SKU: 101-70-118).

Press a button on the Stream Deck → trigger a relay channel → activate a Halloween prop (fog machine, strobe light, animatronic, etc.).

---

## Hardware

| Device | Notes |
|---|---|
| Elgato Stream Deck (any model) | Programmable LCD button controller |
| 4-channel 5V USB Relay Module (SKU 101-70-118) | USB HID device, VID `0x16C0` / PID `0x05DF` |

---

## Requirements

- Python 3.9+
- Linux (tested) or macOS
- `libhidapi` system library

### Install system dependencies (Debian/Ubuntu)

```bash
sudo apt-get install libhidapi-hidraw0 libusb-1.0-0-dev libudev-dev
```

### Install Python dependencies

```bash
pip install -r requirements.txt
```

### Set up udev rules (Linux only — run once)

Without these rules you would need `sudo` every time.

```bash
sudo bash udev_setup.sh
```

Then add your user to the `plugdev` group if needed, and log out/in:

```bash
sudo usermod -aG plugdev $USER
```

---

## Configuration

Edit `config.yaml` to map Stream Deck keys to relay channels.

```yaml
buttons:
  - key: 0          # Stream Deck key index (0 = top-left)
    label: "Fog\nMachine"
    relay: 1         # Relay channel (1–4)
    action: toggle   # toggle | momentary | on | off | all_off
    color_on:  [255, 120, 0]   # button colour when relay is ON
    color_off: [ 30,  30, 30]  # button colour when relay is OFF
```

### Actions

| Action | Behaviour |
|---|---|
| `toggle` | Each press flips the relay ON/OFF |
| `momentary` | Relay ON while button held, OFF on release |
| `on` | Always turn relay ON when pressed |
| `off` | Always turn relay OFF when pressed |
| `all_off` | Turn all relay channels OFF (no `relay` field needed) |

---

## Usage

```bash
python hauntomation.py
# or specify a custom config:
python hauntomation.py --config /path/to/my_config.yaml
```

Press **Ctrl-C** to quit. All relays are turned off on exit.

---

## Project structure

```
hauntomation.py   Main entry point — Stream Deck event loop
usb_relay.py      USBRelay driver class for the HID relay module
config.yaml       Button → relay mapping configuration
requirements.txt  Python dependencies
udev_setup.sh     One-time Linux udev rules installer
```
