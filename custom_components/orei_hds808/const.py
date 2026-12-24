"""Constants for the OREI HDS-808 integration."""

from datetime import timedelta

DOMAIN = "orei_hds808"
DEFAULT_PORT = 8000
PORTS = range(1, 9)  # the HDS-808 has 8 inputs and 8 outputs
SCAN_INTERVAL = timedelta(seconds=30)

# Option keys: input_1..input_8 and output_1..output_8 hold the names
INPUT_KEY = "input_{}"
OUTPUT_KEY = "output_{}"

SERVICE_SET_ROUTE = "set_route"
ATTR_INPUT_ID = "input_id"
ATTR_OUTPUT_ID = "output_id"
