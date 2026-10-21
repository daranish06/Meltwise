"""Time-of-day tariff: what one kWh costs at a given moment."""
from datetime import datetime

import config


def _in_window(hour: float, start: float, end: float) -> bool:
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end      # window that crosses midnight


def band_at(ts: datetime) -> str:
    """Return 'peak', 'offpeak' or 'normal' for a timestamp."""
    hour = ts.hour + ts.minute / 60
    for start, end in config.PEAK_WINDOWS:
        if _in_window(hour, start, end):
            return "peak"
    if config.OFFPEAK_REBATE:
        for start, end in config.OFFPEAK_WINDOWS:
            if _in_window(hour, start, end):
                return "offpeak"
    return "normal"


def rate_at(ts: datetime) -> float:
    """Rupees per kWh at this moment."""
    band = band_at(ts)
    if band == "peak":
        return config.RATE_PER_KWH * config.PEAK_MULTIPLIER
    if band == "offpeak":
        return config.RATE_PER_KWH * (1 - config.OFFPEAK_REBATE)
    return config.RATE_PER_KWH
