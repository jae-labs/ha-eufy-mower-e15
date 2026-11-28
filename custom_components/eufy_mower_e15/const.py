"""Constants for the Eufy Lawn Mower E15 (T2880) integration."""

from __future__ import annotations

DOMAIN = "eufy_mower_e15"
MODEL_E15 = "T2880"
TUYA_PRODUCT_ID_E15 = "bvxrcjxom787vnit"

CONF_DEVICE_ID = "device_id"

# E15 Tuya DP IDs (product bvxrcjxom787vnit)
DP_BATTERY = 8
DP_VOLUME = 26
DP_CHILD_LOCK = 47
DP_RAIN_AUTO_RETURN = 101
DP_WIFI_SIGNAL = 109
DP_MOW_HEIGHT = 110
DP_SAVE_MAP_PROGRESS = 118
DP_STATION_USED_TIME = 125
DP_BLADE_USED_TIME = 126
DP_EDGE_TRIM = 128
DP_WORK_ANGLE_ENABLED = 130
DP_WORK_ANGLE = 131
DP_SMART_NO_GO_ZONES = 132
DP_BIRD_VIEW_CAPTURE = 133
DP_NETWORK = 134
DP_CELLULAR_ENABLED = 137
DP_EDGE_DISTANCE = 139
DP_GPS_ANTI_THEFT = 140
DP_SPARSE_LAWN_OPTIMIZATION = 141

# Mower DP commands (dp_id, value)
MOWER_ACTIONS: dict[str, tuple[int, bool]] = {
    "start": (1, True),
    "pause": (2, True),
    "resume": (2, False),
    "dock": (1, False),
}

PLATFORMS: tuple[str, ...] = ("sensor", "binary_sensor", "button")
