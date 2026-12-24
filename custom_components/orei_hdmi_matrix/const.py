"""Constants for the OREI HDMI matrix integration."""

from datetime import timedelta

DOMAIN = "orei_hdmi_matrix"
DEFAULT_PORT = 8000
MAX_PORTS = 32
SCAN_INTERVAL = timedelta(seconds=30)

CONF_INPUTS = "inputs"
CONF_OUTPUTS = "outputs"
CONF_PROTOCOL = "protocol"

# Option keys: input_1, input_2... and output_1, output_2... hold the names
INPUT_KEY = "input_{}"
OUTPUT_KEY = "output_{}"

SERVICE_SET_ROUTE = "set_route"
ATTR_INPUT_ID = "input_id"
ATTR_OUTPUT_ID = "output_id"
