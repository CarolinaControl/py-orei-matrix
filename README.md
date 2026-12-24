# py-orei-matrix
A custom pyscript solution for the OREI matrix (OREI HDS-808) for Home Assistant.  This script uses the device's TCP/IP control protocol on Port 8000 (default) to send ASCII commands. It exposes services to Home Assistant that you can use in dashboards and automations.

# OREI HDS-808 HDMI Matrix Control for Home Assistant

A custom **[Pyscript](https://github.com/custom-components/pyscript)** integration to control the **OREI HDS-808 8x8 HDMI Matrix** via TCP/IP.

This integration allows you to switch inputs/outputs, control power, and sync status directly from your Home Assistant dashboard without needing IR blasters or complex RS232 adapters.

![Home Assistant](https://img.shields.io/badge/Home%20Assistant-Custom-blue) ![Pyscript](https://img.shields.io/badge/Made%20for-Pyscript-yellow)

![HDMI dashboard with a card for each TV and the current source highlighted](images/dashboard-light.png)

## Features

* **Matrix Routing:** Route any of the 8 HDMI inputs to any of the 8 HDMI outputs.
* **Power Control:** Turn the matrix ON or OFF remotely.
* **Two-Way Feedback:** Checks the matrix every 30 seconds, so changes made with the front-panel buttons or the IR remote show up in Home Assistant within 30 seconds.
* **Ready-made Dashboard:** One card per TV, with the current source lit up, plus an "All TVs" row that switches every screen at once.

## Prerequisites

1.  **OREI HDS-808 Matrix** connected to your network via Ethernet.
2.  **Home Assistant** instance.
3.  **[Pyscript](https://github.com/custom-components/pyscript)** installed (available via HACS).
4.  **[button-card](https://github.com/custom-cards/button-card)** from HACS, only if you want the ready-made dashboard.

## Installation

### Step 1: Install Pyscript
If you haven't already, install **Pyscript** from HACS:
1.  Go to HACS > Integrations > Explore > Search for "Pyscript".
2.  Install and restart Home Assistant.
3.  Add this to `configuration.yaml`, then restart again. The script imports `asyncio` and `logging`, which Pyscript blocks by default:

```yaml
pyscript:
  allow_all_imports: true
```

If you added Pyscript from the Integrations page instead, turn on "Allow all imports" in its options.

### Step 2: Add the Script
1.  Navigate to your Home Assistant config folder (using File Editor or VS Code).
2.  Upload `orei_matrix.py` inside the `pyscript/` folder.
3.  Open the file and set `HOST` to your matrix's IP address. Give the matrix a static IP or a DHCP reservation so it doesn't change.
4.  Run the `pyscript.reload` service, or restart Home Assistant.

## Usage

### Services
The integration exposes the following services you can use in automations:

* service `pyscript.orei_set_route`: Switch inputs.
    * `input_id`: 1-8
    * `output_id`: 1-8, 0 for all outputs, or a list such as `[1, 2]`
* service `pyscript.orei_power`: Turn matrix on/off.
    * `power_state`: "on" or "off"
* service `pyscript.orei_refresh_status`: Force a status update from the matrix.

### Sensors
The script keeps one sensor per output, `sensor.orei_output_1` to `sensor.orei_output_8`, set to the input that output is showing (for example `input_3`). They are filled in when Home Assistant starts, every 30 seconds after that, whenever `pyscript.orei_refresh_status` runs, and right after each `pyscript.orei_set_route`.

### Dashboard

[`examples/hdmi-dashboard.yaml`](examples/hdmi-dashboard.yaml) is the complete dashboard shown above. Each card shows which source its TV is on, and tapping a source switches it. It follows your Home Assistant theme:

![The same dashboard in a dark theme](images/dashboard-dark.png)

The names in the screenshots are examples. To set it up:

1.  Install **button-card** from HACS.
2.  Go to Settings > Dashboards > Add dashboard > New dashboard from scratch, and open it.
3.  Click the pencil, then the three-dot menu > **Raw configuration editor**. Replace everything there with the contents of `examples/hdmi-dashboard.yaml`.
4.  Edit the source names and the TV names, as below, and save.

To add it to a dashboard you already have, don't replace everything. Copy the `button_card_templates:` block to the top level of that dashboard's raw configuration, and add the `HDMI` view to its `views:` list.

**Sources** are listed once, near the top of the file. Every card picks up the change:

```yaml
sources:
  1: { name: Streaming Box, icon: mdi:cast, color: "#3b82f6" }
  2: { name: Game Console, icon: mdi:controller, color: "#0d9488" }
  # ... up to 8
```

**TVs** are one short card each. `output` is the matrix output that TV is plugged into:

```yaml
type: custom:button-card
template: orei_tv
variables:
  output: 1
  tv: Living Room TV
  tv_icon: mdi:sofa
```

Use `output: 0` for a card that switches every TV. The `orei_tv_wide` template puts all 8 buttons in one row for a tablet or desktop. On a phone, use `orei_tv` for that card too, so the names fit.

#### Without button-card

A plain Home Assistant button works too, but it doesn't show which source is active:

```yaml
type: button
name: Living Room - Game Console
icon: mdi:controller
tap_action:
  action: perform-action
  perform_action: pyscript.orei_set_route
  data:
    input_id: 2
    output_id: 1
```

### Troubleshooting
* The `pyscript.orei_*` services don't exist:
   * Check the Home Assistant log for an import error, and make sure `allow_all_imports` is on (Step 1).
* A card says "Button-card template 'orei_tv' is missing":
   * The `button_card_templates:` block must be at the top level of the same dashboard's raw configuration, not inside a view or card.
* Status says "Unknown":
   * The matrix hasn't been polled yet. Click the "Refresh Status" service or wait for the startup trigger.
* Connection Refused:
   * Ensure the Matrix IP is static and correct. Try changing PORT = 8000 to PORT = 23 in orei_matrix.py if 8000 fails.

### Disclaimer
This is a community project and is not affiliated with OREI. Use at your own risk.
