"""GBA input shared by the cold-boot Batman & Robin routes."""


def skip_intro(wait=75):
    # Keep the second press at refresh 221 so menu and combat clocks
    # retain the same phase as the original single-press test routes.
    return ["218 input", "1 input A", "1 input", "5 input A", f"{wait} input"]
