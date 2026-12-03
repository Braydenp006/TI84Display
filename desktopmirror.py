#!/usr/bin/env python3
"""Mirror one monitor to a TI-84 Plus CE running CALC2KEY (v1.5.0). Usage: mirror.py [output name on Wayland | monitor number on X11]"""

import io, os, signal, struct, subprocess, sys, time

from PIL import Image


def zx7_rows(pix):
    """Minimal ZX7: literals, except a row identical to the one above becomes a back-reference."""
    out = bytearray([pix[0]])  # ZX7 starts with one bare literal
    at = left = 0

    def bits(s):
        nonlocal at, left
        for c in s:
            if not left:
                at, left = len(out), 8
                out.append(0)
            left -= 1
            out[at] |= int(c) << left

    i = 1
    while i < len(pix):
        if i % 320 == 0 and pix[i : i + 320] == pix[i - 320 : i]:
            bits("1" + f"{319:017b}")  # match flag, Elias gamma of length-1
            out.append(0x80 | 63)  # offset 320, low 7 bits
            bits("0001")  # offset 320, high 4 bits
            i += 320
        else:
            bits("0")
            out.append(pix[i])
            i += 1
    bits("1" + "0" * 16 + "1")  # end marker
    return bytes(out)


def frame(img):
    """256-entry 1555 palette + ZX7 pixels, what CALC2KEY expects for frames under 51200 bytes."""
    # shortcut: half vertical resolution guarantees the size limit; use a full ZX7 compressor if too blurry
    img = img.resize((320, 120)).resize((320, 240), Image.NEAREST).quantize(256)
    rgb = (img.getpalette() + [0] * 768)[:768]
    pal = [
        (r * 31 // 255) << 10 | (g * 31 // 255) << 5 | b * 31 // 255
        for r, g, b in zip(rgb[::3], rgb[1::3], rgb[2::3])
    ]
    data = struct.pack("<256H", *pal) + zx7_rows(img.tobytes())
    assert len(data) < 51200
    return data


def screenshots(screen):
    """Yield screenshots forever. screen: output name on Wayland, monitor number on X11."""
    if os.environ.get("WAYLAND_DISPLAY"):
        # mss only sees XWayland here (black); grim needs wlr-screencopy (niri has it, Plasma doesn't)
        cmd = ["grim", "-t", "ppm", *(["-o", screen] if screen else []), "-"]
        while True:
            # own session so Ctrl+C doesn't kill grim mid-capture
            yield Image.open(
                io.BytesIO(subprocess.check_output(cmd, start_new_session=True))
            )
    import mss

    with mss.MSS() as sct:
        mon = sct.monitors[int(screen or 1)]
        while True:
            shot = sct.grab(mon)
            yield Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def main():
    import usb.core

    dev = usb.core.find(idVendor=0x0451, idProduct=0xE009)
    if dev is None:
        sys.exit("Calculator not found. Run CALC2KEY first, then plug in the cable.")

    stop = []
    signal.signal(
        signal.SIGINT, lambda *_: stop.append(1)
    )  # finish the frame before quitting

    start = time.time()
    for img in screenshots(sys.argv[1] if len(sys.argv) > 1 else None):
        data = frame(img)
        dev.write(2, struct.pack("<I", len(data)), timeout=5000)
        dev.write(2, data, timeout=5000)
        try:
            dev.read(
                0x81, 64, timeout=5
            )  # discard key presses so the calculator never stalls
        except usb.core.USBTimeoutError:
            pass
        print(f"\r{1 / (time.time() - start):.1f} fps", end="", flush=True)
        if stop:
            break
        start = time.time()
    dev.write(2, bytes(3), timeout=5000)  # tells CALC2KEY to exit
    print()


if __name__ == "__main__":
    main()
