#!/usr/bin/env python3
"""
Niimbot B21 Pro — Interactive Protocol Debugger
Usage:  python niimbot_debug.py --port COM3
        python niimbot_debug.py --usb          (pakai USB004 / win32print)

Ketik `help` di prompt untuk list perintah.
"""
import argparse, math, struct, sys, time, threading

# ── Packet helpers ────────────────────────────────────────────────────────────
def build_pkt(cmd: int, data: bytes) -> bytes:
    chk = cmd ^ len(data)
    for b in data: chk ^= b
    return bytes([0x55, 0x55, cmd, len(data), *data, chk & 0xFF, 0xAA, 0xAA])

def parse_pkts(buf: bytearray):
    pkts = []
    while len(buf) >= 7:
        if buf[0] != 0x55 or buf[1] != 0x55:
            del buf[0]; continue
        dlen = buf[3]
        plen = dlen + 7
        if len(buf) < plen: break
        pkt = buf[:plen]
        if pkt[-2] == 0xAA and pkt[-1] == 0xAA:
            pkts.append((pkt[2], bytes(pkt[4:4+dlen])))
        del buf[:plen]
    return pkts, buf

CMD_NAMES = {
    0x01:"START_PRINT",  0x03:"PAGE_START",   0x13:"SET_DIMENSION",
    0x20:"PRINT_CLEAR",  0x21:"SET_DENSITY",  0x23:"SET_LABEL_TYPE",
    0x40:"GET_INFO",     0x83:"IMG_INDEXED",  0x84:"IMG_EMPTY",
    0x85:"IMAGE_DATA",   0xA3:"PRINT_STATUS", 0xC1:"CONNECT",
    0xDC:"HEARTBEAT",    0xE3:"PAGE_END",     0xF3:"END_PRINT",
    0x1A:"LABEL_INFO",
}

# ── Transport: Serial ─────────────────────────────────────────────────────────
class SerialTransport:
    def __init__(self, port):
        import serial
        self.ser = serial.Serial(port, 115200, timeout=0.5,
                                  xonxoff=False, rtscts=False, dsrdtr=False)
        self.buf = bytearray()
        time.sleep(0.3)
        self.ser.reset_input_buffer()
        print(f"[serial] opened {port}")

    def send(self, data: bytes):
        self.ser.write(data)

    def recv_all(self, timeout=0.5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            chunk = self.ser.read(1024)
            if chunk: self.buf.extend(chunk)
            time.sleep(0.01)
        pkts, self.buf = parse_pkts(self.buf)
        return pkts

    def close(self):
        self.ser.close()

# ── Transport: USB win32print ─────────────────────────────────────────────────
class UsbTransport:
    def __init__(self, printer_name="B21Pro_RAW"):
        import win32print
        self.win32print = win32print
        self.name = printer_name
        self.h = win32print.OpenPrinter(printer_name)
        self.job = None
        print(f"[usb] opened printer '{printer_name}'")

    def _ensure_job(self):
        if self.job is None:
            self.job = self.win32print.StartDocPrinter(self.h, 1, ("niimbot_debug", None, "RAW"))
            self.win32print.StartPagePrinter(self.h)

    def send(self, data: bytes):
        self._ensure_job()
        self.win32print.WritePrinter(self.h, data)

    def recv_all(self, timeout=0.5):
        print("  [usb] NOTE: USB transport is write-only, cannot read ACKs")
        time.sleep(timeout)
        return []

    def flush_job(self):
        if self.job is not None:
            self.win32print.EndPagePrinter(self.h)
            self.win32print.EndDocPrinter(self.h)
            self.job = None

    def close(self):
        self.flush_job()
        self.win32print.ClosePrinter(self.h)

# ── Core send/receive ─────────────────────────────────────────────────────────
def transceive(transport, cmd: int, data: bytes, wait=0.5) -> list:
    pkt = build_pkt(cmd, data)
    name = CMD_NAMES.get(cmd, f"0x{cmd:02X}")
    print(f"  >> TX  cmd={name}({cmd:#04x})  data={data.hex() or '(empty)'}  raw={pkt.hex()}")
    transport.send(pkt)
    time.sleep(0.01)
    responses = transport.recv_all(wait)
    if responses:
        for rcmd, rdata in responses:
            rname = CMD_NAMES.get(rcmd, f"0x{rcmd:02X}")
            print(f"  << RX  cmd={rname}({rcmd:#04x})  data={rdata.hex() or '(empty)'}")
    else:
        print("  << RX  (no response)")
    return responses

def send_oneway(transport, cmd: int, data: bytes):
    pkt = build_pkt(cmd, data)
    name = CMD_NAMES.get(cmd, f"0x{cmd:02X}")
    print(f"  ~> ONE-WAY  cmd={name}({cmd:#04x})  data={data.hex() or '(empty)'}")
    transport.send(pkt)

# ── Preset sequences ──────────────────────────────────────────────────────────
def cmd_connect(t):
    resp = transceive(t, 0xC1, b'\x01')
    if resp:
        for rc, rd in resp:
            if rc == 0xC2 and rd:
                result = rd[0]
                names = {1:"ConnectedNew(proto=1)", 2:"Connected?", 3:"ConnectedV3(need statusdata)"}
                print(f"  ** ConnectResult={result} → {names.get(result, result)}")
                if result == 3:
                    print("  ** ConnectedV3 → call 'statusdata' next!")

def cmd_getinfo(t):      transceive(t, 0x40, b'\x01')
def cmd_statusdata(t):
    """Required after ConnectedV3 — returns protocol version."""
    resp = transceive(t, 0xA5, b'\x01', wait=1.0)
    if resp:
        for rc, rd in resp:
            if rc == 0xB5 and len(rd) > 12:
                n = rd[11] * 100 + rd[12]
                if n >= 204 and n < 300: proto = 3
                elif n >= 302:           proto = 5
                elif n >= 300:           proto = 4
                else:                    proto = 0
                print(f"  ** Protocol version={proto}  raw_n={n}  full={rd.hex()}")

def cmd_density(t,n):    transceive(t, 0x21, bytes([n]), wait=1.0)
def cmd_labeltype(t,n):  transceive(t, 0x23, bytes([n]), wait=1.0)
def cmd_printclear(t):   transceive(t, 0x20, b'\x01', wait=1.0)
def cmd_printstatus(t):  transceive(t, 0xA3, b'\x01', wait=0.5)
def cmd_heartbeat(t):    transceive(t, 0xDC, bytes([1]), wait=0.5)
def cmd_pageend(t):      transceive(t, 0xE3, b'\x01', wait=1.0)
def cmd_endprint(t):     transceive(t, 0xF3, b'\x01', wait=2.0)
def cmd_labelinfo(t):    transceive(t, 0x1A, b'\x00', wait=0.5)

def cmd_printstart(t, variant, copies=1):
    """
    variant:
      1b → original B21V1: data=01
      7b → B1 task: totalPages(u16) + 4 zeros + pageColor
      9b → D110M_V4 (B21 Pro): totalPages(u16) + 4 zeros + color + speed + flag
    """
    if variant == "1b":
        transceive(t, 0x01, b'\x01')
    elif variant == "7b":
        data = struct.pack(">H", copies) + b"\x00\x00\x00\x00\x00"
        transceive(t, 0x01, data)
    elif variant == "9b":
        # totalPages(u16) + 4 zeros + pageColor + speed=1 + flag
        data = struct.pack(">H", copies) + b"\x00\x00\x00\x00\x00\x02\x00"
        transceive(t, 0x01, data)
    else:
        print(f"  unknown variant {variant}, use 1b/7b/9b")

def cmd_setdim(t, rows, cols, variant, copies=1):
    """
    variant:
      4b → rows(u16) + cols(u16)
      6b → rows(u16) + cols(u16) + copies(u16)
     13b → D110M_V4 full 13 bytes
    """
    if variant == "4b":
        data = struct.pack(">HH", rows, cols)
    elif variant == "6b":
        data = struct.pack(">HHH", rows, cols, copies)
    elif variant == "13b":
        data = (struct.pack(">HHH", rows, cols, copies)
                + struct.pack(">H", 0) + bytes([0, 0x00, 0]) + struct.pack(">H", 0))
    else:
        print(f"  unknown variant {variant}"); return
    transceive(t, 0x13, data)

def make_calibration_image(w, h, w_mm, h_mm):
    """
    Calibration ruler image (for thermal encoding: draw in white on black = print on sticker).
    - 2px border rectangle
    - Horizontal tick marks every 5mm along left+right edges (feed direction)
    - Vertical tick marks every 5mm along top+bottom (width direction)
    - Text label every 10mm showing mm position
    - Center crosshair + size label
    """
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    DPM = 300 / 25.4

    # Use L mode: 0=black bg (no-print=white on sticker), 255=white lines (print=black on sticker)
    img = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(img)
    INK = 255  # "ink" = will print as black on sticker

    def px(mm): return round(mm * DPM)

    # Border (2px)
    draw.rectangle([0, 0, w-1, h-1], outline=INK, width=2)

    # Horizontal ticks along left/right edges — feed direction (every 5mm)
    tick_long, tick_short = px(4), px(2)
    for mm in range(0, h_mm + 1, 5):
        y = min(px(mm), h - 1)
        tl = tick_long if (mm % 10 == 0) else tick_short
        draw.line([(2, y), (tl, y)], fill=INK, width=1)
        draw.line([(w-2-tl, y), (w-3, y)], fill=INK, width=1)

    # Vertical ticks along top/bottom edges — width direction (every 5mm)
    for mm in range(0, w_mm + 1, 5):
        x = min(px(mm), w - 1)
        tl = tick_long if (mm % 10 == 0) else tick_short
        draw.line([(x, 2), (x, tl)], fill=INK, width=1)
        draw.line([(x, h-2-tl), (x, h-3)], fill=INK, width=1)

    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except Exception:
        font = ImageFont.load_default()

    # mm labels every 10mm on feed direction (left side)
    for mm in range(10, h_mm, 10):
        y = px(mm)
        draw.text((tick_long + 2, y - 9), f"{mm}", fill=INK, font=font)

    # mm labels every 10mm on width direction (top)
    for mm in range(10, w_mm, 10):
        x = px(mm)
        draw.text((x - 8, tick_long + 1), f"{mm}", fill=INK, font=font)

    # Center crosshair + size label
    cx, cy = w // 2, h // 2
    csize = px(3)
    draw.line([(cx - csize, cy), (cx + csize, cy)], fill=INK, width=1)
    draw.line([(cx, cy - csize), (cx, cy + csize)], fill=INK, width=1)
    draw.text((cx + px(3) + 2, cy - 9), f"{w_mm}x{h_mm}mm", fill=INK, font=font)

    return img.convert("1", dither=Image.Dither.NONE)


def cmd_testprint(t, variant_start, variant_dim, density=3, w_mm=50, h_mm=30, copies=1):
    """Send full print test sequence with calibration ruler image."""
    DPM = 300 / 25.4
    w = (round(w_mm * DPM) + 7) & ~7
    h = round(h_mm * DPM)
    print(f"\n  [testprint] {w_mm}x{h_mm}mm = {w}x{h} dots  start={variant_start} dim={variant_dim} density={density}")

    img = make_calibration_image(w, h, w_mm, h_mm)

    bpr  = math.ceil(w / 8)
    ph   = 591
    chk  = ph // 8 // 3
    use_split = bpr <= chk * 3

    rows = []
    for y in range(img.height):
        line = [img.getpixel((x, y)) for x in range(w)]
        bits = "".join("0" if px == 0 else "1" for px in line)
        rb   = int(bits, 2).to_bytes(bpr, "big")
        if use_split:
            counts = [min(0xFF, sum(bin(b).count("1") for b in rb[:chk])),
                      min(0xFF, sum(bin(b).count("1") for b in rb[chk:2*chk])),
                      min(0xFF, sum(bin(b).count("1") for b in rb[2*chk:]))]
        else:
            # little-endian per niimbluelib: [0, LL, HH]
            total = sum(bin(b).count("1") for b in rb)
            counts = [0, total & 0xFF, (total >> 8) & 0xFF]
        hdr = struct.pack(">H", y) + bytes(counts) + bytes([1])
        rows.append(hdr + rb)

    print(f"  [testprint] encoding done: {len(rows)} rows x {bpr} bytes")
    print()

    cmd_connect(t)
    cmd_density(t, density)
    cmd_labeltype(t, 1)
    cmd_printclear(t)
    cmd_printstart(t, variant_start, copies)
    send_oneway(t, 0xA3, b'\x01')          # dummy PrintStatus (B21 Pro quirk)
    time.sleep(0.05)
    cmd_setdim(t, h, w, variant_dim, copies)

    print(f"  [testprint] sending {len(rows)} image rows...")
    for i, rd in enumerate(rows):
        t.send(build_pkt(0x85, rd))
        time.sleep(0.01)
        if i % 50 == 0:
            print(f"\r    {i}/{len(rows)}", end="", flush=True)
    print(f"\r    {len(rows)}/{len(rows)} done")

    cmd_pageend(t)
    time.sleep(0.3)
    cmd_endprint(t)
    send_oneway(t, 0xDC, bytes([1]))        # dummy Heartbeat (B21 Pro quirk)
    print("\n  [testprint] sequence complete — check printer")


# ── REPL ─────────────────────────────────────────────────────────────────────
HELP = """
COMMANDS
────────────────────────────────────────────────────────
  connect                      Send Connect (0xC1) handshake
  statusdata                   Get printer status data (REQUIRED after ConnectedV3)
  info                         GET_INFO
  density <1-5>                Set label density
  labeltype <1-5>              Set label type (1=WithGaps, 2=Black, 3=Continuous)
  clear                        PRINT_CLEAR (reset state)
  status                       PRINT_STATUS
  heartbeat                    HEARTBEAT Advanced1
  labelinfo                    GET_LABEL_INFO (RFID/paper detect)
  printstart <1b|7b|9b>        START_PRINT with variant
  setdim <rows> <cols> <4b|6b|13b>   SET_DIMENSION
  pageend                      PAGE_END
  endprint                     END_PRINT
  raw <hex>                    Send raw bytes, e.g.  raw 5555210103aaaaaa
  testprint [s=9b] [d=13b] [density=3]   Full black test print
    e.g.  testprint s=1b d=4b density=3
          testprint s=9b d=13b density=5
  sleep <ms>                   Wait N milliseconds
  q / quit / exit              Exit
────────────────────────────────────────────────────────
"""

def run_repl(transport):
    global t
    t = transport
    print(HELP)
    while True:
        try:
            line = input("niimbot> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line: continue
        parts = line.split()
        cmd = parts[0].lower()

        try:
            if cmd in ("q","quit","exit"): break
            elif cmd == "help":           print(HELP)
            elif cmd == "connect":        cmd_connect(t)
            elif cmd == "statusdata":     cmd_statusdata(t)
            elif cmd == "info":           cmd_getinfo(t)
            elif cmd == "density":        cmd_density(t, int(parts[1]))
            elif cmd == "labeltype":      cmd_labeltype(t, int(parts[1]))
            elif cmd == "clear":          cmd_printclear(t)
            elif cmd == "status":         cmd_printstatus(t)
            elif cmd == "heartbeat":      cmd_heartbeat(t)
            elif cmd == "labelinfo":      cmd_labelinfo(t)
            elif cmd == "pageend":        cmd_pageend(t)
            elif cmd == "endprint":       cmd_endprint(t)
            elif cmd == "printstart":
                variant = parts[1] if len(parts) > 1 else "9b"
                copies  = int(parts[2]) if len(parts) > 2 else 1
                cmd_printstart(t, variant, copies)
            elif cmd == "setdim":
                cmd_setdim(t, int(parts[1]), int(parts[2]), parts[3])
            elif cmd == "sleep":
                time.sleep(int(parts[1]) / 1000)
            elif cmd == "raw":
                raw_hex = "".join(parts[1:])
                data = bytes.fromhex(raw_hex)
                print(f"  sending {len(data)} raw bytes: {data.hex()}")
                transport.send(data)
                time.sleep(0.01)
                resp = transport.recv_all(0.5)
                for rc, rd in resp:
                    print(f"  << RX  0x{rc:02X}  {rd.hex()}")
            elif cmd == "testprint":
                kwargs = {"variant_start":"9b","variant_dim":"13b","density":3}
                for arg in parts[1:]:
                    if arg.startswith("s="): kwargs["variant_start"] = arg[2:]
                    elif arg.startswith("d="): kwargs["variant_dim"] = arg[2:]
                    elif arg.startswith("density="): kwargs["density"] = int(arg[8:])
                cmd_testprint(t, **kwargs)
            else:
                print(f"  unknown command '{cmd}' — type help")
        except (IndexError, ValueError) as e:
            print(f"  error: {e}")
        except Exception as e:
            print(f"  ERROR: {e}")

    transport.close()
    print("bye.")


def main():
    parser = argparse.ArgumentParser(description="Niimbot B21 Pro protocol debugger")
    parser.add_argument("--port",    default=None, help="COM port e.g. COM3")
    parser.add_argument("--usb",     action="store_true", help="Use win32print to USB004")
    parser.add_argument("--printer", default="B21Pro_RAW", help="Printer name for --usb mode")
    args = parser.parse_args()

    if args.usb:
        transport = UsbTransport(args.printer)
    elif args.port:
        transport = SerialTransport(args.port)
    else:
        print("ERROR: specify --port COM3  or  --usb")
        sys.exit(1)

    run_repl(transport)


if __name__ == "__main__":
    main()
