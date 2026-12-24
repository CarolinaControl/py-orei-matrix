# OREI HDMI Matrix for Home Assistant

Control an **OREI HDMI matrix** from Home Assistant over your network. No Pyscript, IR blasters or RS-232 adapters needed.

![HDMI dashboard with a card for each TV and the current source highlighted](images/dashboard-light.png)

## Features

* **A source picker for each TV**, using your own names for sources and TVs.
* **A power switch** for the matrix.
* **Confirmed switching:** after each change it asks the matrix what is showing. If the matrix didn't switch, you get an error instead of a wrong status.
* **Front-panel and remote changes** show up within 30 seconds.
* **A ready-made dashboard**, including a card that switches every TV at once.

## Supported models

The integration detects which commands your matrix uses, and how many inputs and outputs it has.

| Models | Status |
| --- | --- |
| HDS-808 | **Tested** on a real matrix |
| HDS-816 | Experimental, same commands as the HDS-808 |
| UHD models, such as the UHD-808 and UHD-1616 | Experimental, written from the manuals |
| BK models, such as the BK-404 and BK-808 | Experimental, written from the manuals |

If you have an experimental model, please [open an issue](https://github.com/carolinaControl/py-orei-matrix/issues) to say whether it works. Include the model name and, if it doesn't, a debug log (see [Troubleshooting](#troubleshooting)).

## Requirements

* An OREI matrix connected by Ethernet, with a static IP or DHCP reservation.
* Home Assistant 2026.10 or newer.

## Installation

1.  In Home Assistant, open the **Marketplace** (HACS) and add `https://github.com/carolinaControl/py-orei-matrix` as a custom repository, type **Integration**.
2.  Download **OREI HDMI Matrix** and restart Home Assistant.
3.  Go to **Settings > Devices & services > Add integration** and pick **OREI HDMI Matrix**.
4.  Enter the matrix's IP address, check the number of inputs and outputs it found, then name your sources and TVs.

To install by hand, copy `custom_components/orei_hdmi_matrix` into the `custom_components` folder of your Home Assistant config, then continue from the restart in step 2.

To rename sources or TVs later, open the integration and choose **Configure**. If the matrix's address changes, choose **Reconfigure**.

## Entities

| Entity | What it does |
| --- | --- |
| `select.orei_hdmi_matrix_output_1`, `_2` and so on | The source each TV is showing. Pick another to switch. |
| `switch.orei_hdmi_matrix_power` | Turns the matrix on or off. |

Each picker also has `input_id`, `output_id` and `output_name` attributes for use in dashboards and templates.

## Automations

Pick a source by name:

```yaml
action: select.select_option
target:
  entity_id: select.orei_hdmi_matrix_output_1
data:
  option: Game Console
```

Or switch by number with `orei_hdmi_matrix.set_route`, which can change several TVs at once:

```yaml
action: orei_hdmi_matrix.set_route
data:
  input_id: 2
  output_id: [1, 3]   # one output, a list, or 0 for every output
```

## Dashboard

[`examples/hdmi-dashboard.yaml`](examples/hdmi-dashboard.yaml) is the complete dashboard shown above. It follows your theme:

![The same dashboard in a dark theme](images/dashboard-dark.png)

1.  Install **[button-card](https://github.com/custom-cards/button-card)** from the Marketplace (HACS).
2.  Go to **Settings > Dashboards > Add dashboard > New dashboard from scratch**, and open it.
3.  Click the pencil, then the three-dot menu > **Raw configuration editor**. Replace everything there with the contents of the example file.

The names in the screenshots are examples; yours come from the integration. The cards hold up to 8 sources, and hide the buttons your matrix doesn't have. In the file, choose an icon and color for each source, then arrange the TV cards by room and delete any you don't need:

```yaml
type: custom:button-card
template: orei_tv
variables:
  output: 1          # the matrix output, or 0 for every TV
  tv_icon: mdi:sofa
```

To add it to a dashboard you already have, copy the `button_card_templates:` block to the top level of that dashboard's raw configuration, and add the `HDMI` view to its `views:` list.

## Moving from the Pyscript version

Version 1 was a Pyscript file, `orei_matrix.py`. After installing the integration:

1.  In your automations, scripts and dashboards, replace `pyscript.orei_set_route` with `orei_hdmi_matrix.set_route`. The fields are the same.
2.  Replace `pyscript.orei_power` with `switch.turn_on` or `switch.turn_off` on `switch.orei_hdmi_matrix_power`.
3.  Replace `sensor.orei_output_1` to `_8` with `select.orei_hdmi_matrix_output_1` to `_8`. The state is now the source's name; the number is in the `input_id` attribute.
4.  Delete `pyscript/orei_matrix.py` and reload Pyscript. Don't leave both running: the matrix can garble replies when two connections overlap.

## Troubleshooting

* **"Could not get a reply from the matrix" during setup:** check the IP address and port. The default port is 8000; some models also answer on 23.
* **The TVs show as unavailable:** Home Assistant can't reach the matrix. It keeps trying every 30 seconds.
* **"Button-card template 'orei_tv' is missing":** the `button_card_templates:` block must be at the top level of the same dashboard's raw configuration, not inside a view or card.
* **Anything else:** turn on debug logging on the integration's page. The log shows each command and the matrix's reply.

## Development

```
pip install pytest-homeassistant-custom-component
pytest
```

The tests run against a fake matrix, so no hardware is needed.

## Disclaimer

This is a community project and is not affiliated with OREI. Use at your own risk.
