"""MeltWise settings.

Every number here is an example value used for the prototype. Replace them
with a real foundry's figures (furnace rating, tariff, shift times) once
you have them; nothing else in the code needs to change.
"""

# ---------------------------------------------------------------- furnace
RATED_KW = 600          # melting power of the furnace (kW)
HOLD_KW = 160           # typical power while holding molten metal (kW)
BATCH_TONNES = 1.0      # metal per batch (tonnes), used for kWh per tonne
SUPPLY_VOLTAGE = 415    # three-phase line voltage (V), for current estimates

# ---------------------------------------------------------------- shift
SHIFT_START = "08:00"
SHIFT_HOURS = 12

# ---------------------------------------------------------------- tariff
# Example HT industrial time-of-day tariff (Tamil Nadu style).
# Check your state's current tariff order before using real money figures.
RATE_PER_KWH = 7.86             # normal rate, rupees per kWh
PEAK_MULTIPLIER = 1.25          # peak hours cost 25% more
PEAK_WINDOWS = [(6, 10), (18, 22)]          # hours, 24h clock
OFFPEAK_REBATE = 0.05           # night rebate (set to 0 to disable)
OFFPEAK_WINDOWS = [(22, 5)]

# ---------------------------------------------------------------- state detection
# Power bands used by the edge engine to recognise what the furnace is doing.
MELT_KW = 400           # above this: melting
HOLD_KW_MIN = 100       # between this and MELT_KW: holding
ACTIVE_KW = 30          # between this and HOLD_KW_MIN: charging or tapping
                        # below ACTIVE_KW: idle / off
DWELL_SECONDS = 60      # a new state must persist this long before it is accepted
TAP_MAX_MINUTES = 10    # low power longer than this after tapping = charging next batch

# ---------------------------------------------------------------- alerts
ALLOWED_HOLD_MINUTES = 15   # holding up to this is treated as normal
HOLD_ALERT_MINUTES = 20     # ask the operator "are moulds ready?" after this
SNOOZE_MINUTES = 10         # "Delay" postpones the next prompt by this much
ESCALATE_MINUTES = 10       # unanswered alert is escalated to the supervisor

# ---------------------------------------------------------------- demo
DEFAULT_SPEED = 120     # simulated seconds per real second (12 h shift ~ 6 min)
DB_PATH = "data/meltwise.db"
