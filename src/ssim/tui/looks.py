"""The colours of the app, all in one place. The gas has its own in render.py. CSS gets the ones in VARIABLES as $paper, $can and so on."""

# The page, what stands out from it a little, lines around panels, and text
BACK, RAISED, LINE, INK, DIM = 0x0C1014, 0x181C24, 0x343C4A, 0xEEF1F6, 0x8B93A3
# What is selected or comes next, the text on it, a hint of it behind things, and its softer form for titles and keys
HOT, ON_HOT, TINT, WARM = 0xFF8A24, 0x14100A, 0x2C1E10, 0xFFB14A
GOOD, WAIT, BAD = 0x5FE0A0, 0xFFC247, 0xFF6B6B
# Behind charts and scales, and behind the 3D picture
PAPER, STAGE = BACK, 0x12151A
TEXT, GRID = 0xC9D1D9, 0x2D333B
CAN, BARE, LIMIT = 0xFFA657, 0x6CB6FF, 0xFF6B6B
# The column of the moment, the part that was played, and the dot at its end
NOW, PLAYED, KNOB = 0x3A4250, 0xE0904A, 0xFFC27A
# From the rear chamber to the front one
CHAMBERS = (0xFFE066, 0xFF9240, 0xFF5C7C, 0xC870FF, 0x688CFF, 0x48D4DC)


def css(colour: int) -> str:
    return f"#{colour:06x}"


def mixed(colour: int, other: int, share: float) -> int:
    """`share` of the other one in it"""
    return sum(round((colour >> at & 255) * (1 - share) + (other >> at & 255) * share) << at for at in (16, 8, 0))


VARIABLES = {name: css(colour) for name, colour in {
    "paper": PAPER, "stage": STAGE, "can": CAN, "bare": BARE, "line": LINE, "dim": DIM, "on-hot": ON_HOT, "tint": TINT,
    "text-accent": WARM, "text-primary": HOT, "text-success": GOOD, "text-warning": WAIT, "text-error": BAD}.items()}
