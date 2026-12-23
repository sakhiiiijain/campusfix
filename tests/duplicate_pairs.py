"""Hand-written pairs for the duplicate matcher: (text a, text b, same problem?).

All pairs are assumed to share a location and category, because the matcher only ever compares
those. They were written for this project and are not real complaints, so scores on them say
the matcher behaves as designed, not how it will do on campus.

TUNE was used while adjusting similarity.py. HOLDOUT was written before its first run and is
only used for reporting.
"""

TUNE = [
    ("Tap leaking in washroom", "faucet dripping since monday", True),
    ("Fan not working", "ceiling fan stopped working yesterday", True),
    ("Fan makes loud noise", "The fan is very noisy at night, cannot sleep", True),
    ("Tube light is flickering", "light blinking continuously", True),
    ("WiFi not working", "no internet in my room since last night", True),
    ("Drain blocked in shower", "Water not draining, drain is choked", True),
    ("Flush not working", "flush broken in second toilet", True),
    ("Door lock jammed", "lock is stuck, key does not turn", True),
    ("Geyser not heating water", "water heater dead, only cold water", True),
    ("Cupboard door broken", "almirah door hinge came off", True),
    ("Rats in the corridor", "saw a mouse near the rooms", True),
    ("Power socket sparking", "plug point gives sparks when I charge my laptop", True),
    ("Water purifier not working", "RO is not dispensing water", True),
    ("Garbage not collected", "dustbins overflowing for three days", True),
    ("Window glass cracked", "window pane shattered", True),
    ("Fan not working", "Light not working", False),
    ("Tap leaking in washroom", "Flush not working in washroom", False),
    ("Chair is broken", "Bed is broken", False),
    ("Switch is broken", "Fan is making noise", False),
    ("Shower has no water", "Drain is blocked", False),
    ("Cockroaches in the room", "Rats in the room", False),
    ("Window will not close", "Cupboard lock missing", False),
    ("Projector not turning on", "LAN port is dead", False),
    ("Geyser gives electric shock", "Wash basin pipe leaking", False),
    ("Table drawer stuck", "Door does not close properly", False),
    ("Light bulb fused", "Socket not working", False),
]

HOLDOUT = [
    ("tap is leaking pls fix", "Water leakage from the tap near the last basin", True),
    ("Washbasin clogged", "sink is blocked and water stays in it", True),
    ("Fan regulator broken", "fan speed cannot be changed, regulator not working", True),
    ("No electricity in room", "power cut only in our room", True),
    ("Wifi very slow", "internet speed is terrible after 10pm", True),
    ("Toilet door latch missing", "cannot lock the toilet door", True),
    ("Cieling fan wobbles", "ceiling fan is shaking badly", True),
    ("AC not cooling", "air conditioner blows warm air", True),
    ("Mosquito net torn on window", "window mesh has a big hole", True),
    ("Wasp nest outside window", "bees near our window, hive is growing", True),
    ("Lift stuck on 2nd floor", "elevator not moving", True),
    ("Washing machine leaking", "washer floods the floor every cycle", True),
    ("Bulb fused in corridor", "corridor is completely dark at night", True),
    ("Water coming from ceiling", "roof seepage near my bed", True),
    ("Bad smell from drain", "drain stinks", True),
    ("Shower head broken", "shower not working", True),
    ("Tap leaking", "Tap has no water", False),
    ("Fan not working", "Socket near the bed not working", False),
    ("Bed frame broken", "Study table leg broken", False),
    ("Door hinge loose", "Window hinge loose", False),
    ("Dirty toilet", "Dustbin not emptied", False),
    ("Light not working near stairs", "Fan not working near stairs", False),
    ("WiFi router missing", "Projector cable missing", False),
    ("Pipe burst in washroom", "Mirror broken in washroom", False),
    ("Dog sleeping in corridor", "Monkeys entering corridor", False),
    ("CCTV camera not working", "Fire extinguisher expired", False),
    ("Switchboard loose", "Tube light flickering", False),
    ("Wall paint peeling", "Floor tile cracked", False),
    ("Geyser leaking", "Shower leaking", False),
    ("Purifier filter needs change", "Fridge not cooling", False),
]
