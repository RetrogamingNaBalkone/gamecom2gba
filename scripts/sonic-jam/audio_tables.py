"""Expected cartridge banks in the Sonic Jam GBA image."""


def music_tables(cart):
    # Flip both sign bits before the mixer subtracts eight from each nibble.
    wave = cart[0x41ed1:0x41ee1]
    return cart[0x40000:0x41ed1] + bytes(v ^ 0x88 for v in wave) + cart[0x41ee1:0x60000]
