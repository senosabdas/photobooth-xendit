#!/usr/bin/env python3
"""
Print photobooth images to Niimbot B21 Pro via USB Serial (COM port).
Protocol: https://github.com/AndBondStyle/niimprint

No extra packages needed — uses pyserial + Pillow (already installed).

Usage:
  python niimbot_print.py photo.jpg
  python niimbot_print.py photo.jpg --port COM3 --copies 2
  python niimbot_print.py photo.jpg --brightness 20 --contrast 30 --density 4
  python niimbot_print.py --test --port COM3
  python niimbot_print.py --list-ports
"""

import argparse
import datetime
import math
import struct
import sys
import time

import serial
import serial.tools.list_ports
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

# ── Defaults (override via CLI args or share_command in photobooth admin) ─────
NIIMBOT_VID       = 0x3513
BAUD_RATE         = 115200
DOTS_PER_MM       = 300 / 25.4   # B21 Pro = 300 DPI ≈ 11.81 dots/mm (printhead = 591 dots @ 50mm)

DEFAULT_WIDTH_MM   = 50
DEFAULT_HEIGHT_MM  = 30
DEFAULT_DENSITY    = 3    # 1-5
DEFAULT_BRIGHTNESS = 0    # -100 … +100
DEFAULT_CONTRAST   = 0    # -100 … +100
DEFAULT_THRESHOLD  = 128  # 0-255 for hard B&W (only when --no-dither)

PRINTHEAD_PIXELS   = 591  # B21 Pro printhead width — used for count mode decision


# ── Protocol (D110M_V4 print task — used by B21 Pro per niimbluelib) ──────────
class Cmd:
    CONNECT           = 0xC1   # handshake — establishes protocol session
    GET_INFO          = 0x40
    SET_LABEL_DENSITY = 0x21
    SET_LABEL_TYPE    = 0x23
    START_PRINT       = 0x01   # 9-byte payload for D110M_V4
    END_PAGE_PRINT    = 0xE3
    SET_DIMENSION     = 0x13   # 13-byte payload for D110M_V4
    IMAGE_DATA        = 0x85
    END_PRINT         = 0xF3
    PRINT_CLEAR       = 0x20
    PRINT_STATUS      = 0xA3   # status poll for D110M_V4
    HEARTBEAT         = 0xDC
    GET_LABEL_INFO    = 0x1A

RESP_OFFSET_DEFAULT = 1
RESP_OFFSET_SET     = 16   # SET_LABEL_TYPE, SET_LABEL_DENSITY, PRINT_CLEAR, PRINT_STATUS
PACKET_INTERVAL_S   = 0.01 # 10ms between packets — matches niimbluelib default packetIntervalMs


def _build_packet(cmd: int, data: bytes) -> bytes:
    checksum = cmd ^ len(data)
    for b in data:
        checksum ^= b
    return bytes([0x55, 0x55, cmd, len(data), *data, checksum & 0xFF, 0xAA, 0xAA])


def _parse_packets(buf: bytearray) -> tuple[list[tuple[int, bytes]], bytearray]:
    packets = []
    while len(buf) >= 7:
        if buf[0] != 0x55 or buf[1] != 0x55:
            del buf[0]
            continue
        data_len = buf[3]
        pkt_len  = data_len + 7
        if len(buf) < pkt_len:
            break
        pkt = buf[:pkt_len]
        if pkt[-2] == 0xAA and pkt[-1] == 0xAA:
            packets.append((pkt[2], bytes(pkt[4:4 + data_len])))
        del buf[:pkt_len]
    return packets, buf


# ── COM port ──────────────────────────────────────────────────────────────────
def find_niimbot_port() -> str | None:
    for p in serial.tools.list_ports.comports():
        if p.vid == NIIMBOT_VID or (p.description and "niimbot" in p.description.lower()):
            return p.device
    return None


def list_ports():
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        print("No serial ports found.")
        return
    print(f"{'PORT':<10} {'VID':<8} DESCRIPTION")
    print("-" * 60)
    for p in sorted(ports, key=lambda x: x.device):
        vid    = hex(p.vid) if p.vid else "-"
        desc   = p.description or "-"
        marker = "  <-- Niimbot" if (p.vid == NIIMBOT_VID or "niimbot" in desc.lower()) else ""
        print(f"{p.device:<10} {vid:<8} {desc}{marker}")


# ── Image processing ──────────────────────────────────────────────────────────
def generate_test_image(width_mm: float, height_mm: float) -> Image.Image:
    """Generate a simple test label (returns 1-bit image for encode_rows)."""
    w = round(width_mm * DOTS_PER_MM)
    h = round(height_mm * DOTS_PER_MM)
    w = (w + 7) & ~7

    # Draw in L mode: 0=no-print (white on sticker), 255=print (black on sticker)
    img = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(img)
    INK = 255

    def _font(size: int):
        for name in ["arialbd.ttf", "arial.ttf", "DejaVuSans.ttf"]:
            try:
                return ImageFont.truetype(name, max(8, size))
            except Exception:
                pass
        return ImageFont.load_default()

    cx, cy = w // 2, h // 2
    draw.text((cx, cy - h // 5), "TEST PRINT",
              fill=INK, font=_font(h // 5), anchor="mm")
    draw.text((cx, cy + h // 8), datetime.datetime.now().strftime("%d/%m %H:%M"),
              fill=INK, font=_font(h // 8), anchor="mm")
    bw = 3
    draw.rectangle([bw, bw, w - bw - 1, h - bw - 1], outline=INK, width=bw)
    return img.convert("1", dither=Image.Dither.NONE)


def process_image(
    path: str,
    width_mm: float,
    height_mm: float,
    brightness: int  = DEFAULT_BRIGHTNESS,
    contrast: int    = DEFAULT_CONTRAST,
    threshold: int   = DEFAULT_THRESHOLD,
    dither: bool     = True,
    rotate: int      = 0,
    fit_mode: str    = "cover",   # cover | contain | stretch
) -> Image.Image:
    """Load, filter, and convert image to 1-bit for Niimbot thermal printing."""
    w_dots = round(width_mm  * DOTS_PER_MM)
    h_dots = round(height_mm * DOTS_PER_MM)
    # Width MUST be multiple of 8 — printer reads whole bytes per row.
    # Misaligned width causes horizontal black streaks on B21 Pro.
    w_dots = (w_dots + 7) & ~7

    img = Image.open(path).convert("RGB")

    # Rotate
    if rotate:
        img = img.rotate(-rotate, expand=True)  # negative = clockwise

    # Fit to label size
    if fit_mode == "contain":
        img.thumbnail((w_dots, h_dots), Image.LANCZOS)
        bg = Image.new("RGB", (w_dots, h_dots), (255, 255, 255))
        offset = ((w_dots - img.width) // 2, (h_dots - img.height) // 2)
        bg.paste(img, offset)
        img = bg
    elif fit_mode == "stretch":
        img = img.resize((w_dots, h_dots), Image.LANCZOS)
    else:  # cover (default)
        img = ImageOps.fit(img, (w_dots, h_dots), method=Image.LANCZOS)

    # Brightness  (factor: 0=black, 1=original, 2=double)
    if brightness != 0:
        factor = 1.0 + brightness / 100.0
        img = ImageEnhance.Brightness(img).enhance(max(0.0, factor))

    # Contrast  (factor: 0=flat grey, 1=original, >1=more contrast)
    if contrast != 0:
        factor = 1.0 + contrast / 100.0
        img = ImageEnhance.Contrast(img).enhance(max(0.0, factor))

    # Convert to grayscale
    img = img.convert("L")

    # Invert then to 1-bit (Niimbot: 1=print, PIL 1-bit: 0=black after invert)
    img = ImageOps.invert(img)
    if dither:
        img = img.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
    else:
        # Hard threshold: invert is already applied, so threshold value is reversed
        img = img.point(lambda x: 255 if x > (255 - threshold) else 0).convert("1", dither=Image.Dither.NONE)

    return img


def encode_rows(img: Image.Image, printhead_pixels: int = PRINTHEAD_PIXELS) -> list[bytes]:
    """Encode 1-bit image into Niimbot PrintBitmapRow (0x85) payloads.

    Header (6 bytes): row_y(u16 BE) + count(3 bytes) + repeat(u8)
    Count has TWO modes (auto-selected based on row size vs printhead):
      - split: [count_a, count_b, count_c]   (when bytes/row <= printhead/8/3 * 3)
      - total: [0, total_high, total_low]    (when bytes/row exceeds split capacity)
    B21 Pro (591 px printhead) → chunk=24 bytes, split limit=72 bytes.
    50mm @ 300dpi = 74 bytes → MUST use total mode.
    """
    w = img.width
    bytes_per_row = math.ceil(w / 8)
    chunk_size    = printhead_pixels // 8 // 3      # 24 bytes for B21 Pro
    use_split     = bytes_per_row <= chunk_size * 3  # 74 <= 72 → False

    rows = []
    for y in range(img.height):
        line = [img.getpixel((x, y)) for x in range(w)]
        bits = "".join("0" if px == 0 else "1" for px in line)
        row_bytes = int(bits, 2).to_bytes(bytes_per_row, "big")

        if use_split:
            counts = [
                min(0xFF, sum(bin(b).count("1") for b in row_bytes[:chunk_size])),
                min(0xFF, sum(bin(b).count("1") for b in row_bytes[chunk_size:2 * chunk_size])),
                min(0xFF, sum(bin(b).count("1") for b in row_bytes[2 * chunk_size:])),
            ]
        else:
            # little-endian per niimbluelib utils.js: parts = [0, LL, HH]
            total  = sum(bin(b).count("1") for b in row_bytes)
            counts = [0, total & 0xFF, (total >> 8) & 0xFF]

        header = struct.pack(">H", y) + bytes(counts) + bytes([1])  # repeat = 1
        rows.append(header + row_bytes)
    return rows


# ── Printer client ────────────────────────────────────────────────────────────
class NiimbotPrinter:
    def __init__(self, port: str):
        self._ser = serial.Serial(port, BAUD_RATE, timeout=0.5,
                                   xonxoff=False, rtscts=False, dsrdtr=False)
        self._buf = bytearray()
        time.sleep(0.3)
        self._ser.reset_input_buffer()

    def close(self):
        if self._ser.is_open:
            self._ser.close()

    def _recv(self) -> list[tuple[int, bytes]]:
        chunk = self._ser.read(1024)
        if chunk:
            self._buf.extend(chunk)
        packets, self._buf = _parse_packets(self._buf)
        return packets

    def _transceive(self, cmd: int, data: bytes, resp_offset: int = RESP_OFFSET_DEFAULT, timeout_s: float = 0.6) -> bytes | None:
        resp_code = cmd + resp_offset
        time.sleep(PACKET_INTERVAL_S)  # match niimbluelib packetIntervalMs
        self._ser.write(_build_packet(cmd, data))
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            for pkt_type, pkt_data in self._recv():
                if pkt_type == resp_code:
                    return pkt_data
            time.sleep(0.05)
        return None

    def connect(self) -> bytes | None:
        """Required handshake — establishes protocol session. Response byte = ConnectResult."""
        return self._transceive(Cmd.CONNECT, b'\x01')

    def get_printer_status_data(self) -> bytes | None:
        """Required after ConnectedV3 — determines actual protocol version (3/4/5)."""
        return self._transceive(0xA5, b'\x01', resp_offset=16)

    def get_info(self) -> bytes | None:
        return self._transceive(Cmd.GET_INFO, b'\x01')

    def get_label_info(self) -> bytes | None:
        return self._transceive(Cmd.GET_LABEL_INFO, b'\x00')

    def set_label_density(self, n: int):
        return self._transceive(Cmd.SET_LABEL_DENSITY, bytes([n]), RESP_OFFSET_SET)

    def set_label_type(self, n: int):
        return self._transceive(Cmd.SET_LABEL_TYPE, bytes([n]), RESP_OFFSET_SET)

    def print_clear(self):
        return self._transceive(Cmd.PRINT_CLEAR, b'\x01', RESP_OFFSET_SET)

    def start_print_9b(self, total_pages: int = 1, page_color: int = 0, speed: int = 2):
        """D110M_V4 9-byte variant: totalPages(u16 BE) + 4 zero pad + pageColor + speed + flag."""
        payload = struct.pack(">H", total_pages) + b"\x00\x00\x00\x00" + bytes([page_color, speed, 0x00])
        return self._transceive(Cmd.START_PRINT, payload)

    def end_page_print(self):
        return self._transceive(Cmd.END_PAGE_PRINT, b'\x01', timeout_s=5.0)

    def set_dimension_13b(self, rows: int, cols: int, copies: int = 1):
        """D110M_V4 13-byte variant: rows + cols + copies + cutHeight(0) + cutType(0) + 0x00 + sendAll(0) + partHeight(0)."""
        payload = (
            struct.pack(">HHH", rows, cols, copies)
            + struct.pack(">H", 0)        # cutHeight
            + bytes([0, 0x00, 0])         # cutType, pad, sendAll
            + struct.pack(">H", 0)        # partHeight
        )
        return self._transceive(Cmd.SET_DIMENSION, payload)

    def end_print(self) -> bool:
        resp = self._transceive(Cmd.END_PRINT, b'\x01')
        return bool(resp and resp[0])

    def send_oneway(self, cmd: int, data: bytes):
        """Send without waiting for response — absorbs B21 Pro's dropped first packet quirk."""
        self._ser.write(_build_packet(cmd, data))

    def set_auto_shutdown_time(self, level: int = 4):
        """Set firmware auto-shutdown timer. Cmd 0x27.
        Valid values (per niimbluelib AutoShutdownTime enum):
          1 = ~15 min, 2 = ~30 min, 3 = ~45-60 min, 4 = 60 min or NEVER (model dependent).
        B21 Pro: value 4 is effectively 'never' — use this to keep printer awake."""
        if level < 1 or level > 4:
            level = 4
        return self._transceive(0x27, bytes([level]), RESP_OFFSET_SET)

    def get_print_status(self) -> bytes | None:
        return self._transceive(Cmd.PRINT_STATUS, b'\x01', RESP_OFFSET_SET)

    def print_image(self, img: Image.Image, density: int = 3, copies: int = 1):
        # ── Init phase ─────────────────────────────────────────────
        connect_resp = self.connect()                # required handshake
        connect_result = connect_resp[0] if connect_resp else 0
        print(f"  Connect : {connect_resp.hex() if connect_resp else 'no response'} (result={connect_result})")
        if connect_result == 3:                      # ConnectedV3 — must call statusdata
            sd = self.get_printer_status_data()
            print(f"  StatusData: {sd.hex() if sd else 'no response'}")
        self.set_auto_shutdown_time(4)               # max timer — 'never' on B21 Pro
        self.set_label_density(density)
        self.set_label_type(1)   # 1 = WithGaps (gap paper)
        self.print_clear()
        self.start_print_9b(total_pages=copies)

        rows       = encode_rows(img)
        total_rows = len(rows)

        for copy_n in range(copies):
            if copies > 1:
                print(f"  Copy {copy_n + 1}/{copies}...")

            # ── B21 Pro quirk: dummy printStatus to absorb first-packet drop ─
            self.send_oneway(Cmd.PRINT_STATUS, b'\x01')
            time.sleep(0.05)

            # ── No pageStart in D110M_V4 ─ go straight to setDimension ─
            self.set_dimension_13b(img.height, img.width, copies=1)

            for i, row_data in enumerate(rows):
                self._ser.write(_build_packet(Cmd.IMAGE_DATA, row_data))
                time.sleep(PACKET_INTERVAL_S)   # pace image stream — prevents buffer overrun
                if i % 40 == 0:
                    pct = int(i / total_rows * 100)
                    print(f"\r  Sending... {pct}%", end='', flush=True)

            print(f"\r  Sending... 100%")
            self.end_page_print()

        # ── Wait for printer to physically finish all buffered rows ───────────
        # end_page_print returns as soon as E4 ACK arrives (~0.1s), but the
        # printer is still thermally printing queued rows.  END_PRINT sent too
        # early aborts at the current row (visible as partial print).
        time.sleep(3.0)
        print("  Waiting for printer...", end='', flush=True)
        resp = self._transceive(Cmd.END_PRINT, b'\x01', timeout_s=5.0)
        finished = bool(resp and resp[0])
        # Absorb post-PrintEnd dropped packet
        self.send_oneway(Cmd.HEARTBEAT, bytes([1]))   # Advanced1
        print(" done." if finished else " (timeout — may still be printing)")


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Print photo to Niimbot B21 Pro via USB Serial",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Photobooth share_command example:
  "F:\\...\\python.exe" "F:\\...\\niimbot_print.py" {filename} --port {printer_name} --copies {copies}

Admin → Printer Setup:
  printer_name = COM3   (or leave empty for auto-detect)

Image filter examples:
  --brightness 20 --contrast 30          (brighten + more contrast)
  --brightness -10 --no-dither           (hard B&W, slightly darker)
  --rotate 90                            (rotate label)
  --fit contain                          (letterbox instead of crop)
""",
    )

    # ── Positional ────────────────────────────────────────────────────────────
    parser.add_argument("filename",     nargs="?",           help="Image file to print")
    parser.add_argument("--test",       action="store_true", help="Print a built-in test label (no filename needed)")

    # ── Connection ────────────────────────────────────────────────────────────
    parser.add_argument("--port",       default=None,        help="COM port (e.g. COM3). Auto-detected if empty.")
    parser.add_argument("--list-ports", action="store_true", help="List serial ports and exit")

    # ── Label size ────────────────────────────────────────────────────────────
    parser.add_argument("--width",      type=float, default=DEFAULT_WIDTH_MM,   help=f"Label width mm  (default {DEFAULT_WIDTH_MM})")
    parser.add_argument("--height",     type=float, default=DEFAULT_HEIGHT_MM,  help=f"Label height mm (default {DEFAULT_HEIGHT_MM})")

    # ── Print settings ────────────────────────────────────────────────────────
    parser.add_argument("--copies",     type=int,   default=1,                  help="Copies (default 1)")
    parser.add_argument("--density",    type=int,   default=DEFAULT_DENSITY,    help="Density 1-5 (default 3). Higher = darker.")

    # ── Image filters ─────────────────────────────────────────────────────────
    parser.add_argument("--brightness", type=int,   default=DEFAULT_BRIGHTNESS, help="Brightness -100..+100 (default 0)")
    parser.add_argument("--contrast",   type=int,   default=DEFAULT_CONTRAST,   help="Contrast   -100..+100 (default 0)")
    parser.add_argument("--threshold",  type=int,   default=DEFAULT_THRESHOLD,  help="B&W threshold 0-255 (default 128, only with --no-dither)")
    parser.add_argument("--no-dither",  action="store_true",                    help="Hard B&W threshold instead of Floyd-Steinberg dithering")
    parser.add_argument("--rotate",     type=int,   default=0, choices=[0, 90, 180, 270], help="Rotate image clockwise (default 0)")
    parser.add_argument("--fit",        default="cover", choices=["cover", "contain", "stretch"],
                                                                                help="Fit mode: cover=crop (default), contain=letterbox, stretch=distort")
    parser.add_argument("--save-debug",    metavar="PATH",                      help="Save processed 1-bit image to PATH before printing (for inspection)")
    parser.add_argument("--detect-label",  action="store_true",                 help="Query printer for NFC label info and exit (no print)")
    parser.add_argument("--keepalive",     action="store_true",                 help="Lightweight wake-ping: connect, disable auto-shutdown, heartbeat, close (no print)")

    args = parser.parse_args()

    # ── list-ports ────────────────────────────────────────────────────────────
    if args.list_ports:
        list_ports()
        return

    # ── keepalive ─────────────────────────────────────────────────────────────
    if args.keepalive:
        port = args.port if args.port else find_niimbot_port()
        if not port:
            print("ERROR: Niimbot not found. Use --port COM3.", file=sys.stderr)
            sys.exit(1)
        try:
            printer = NiimbotPrinter(port)
        except serial.SerialException as e:
            print(f"ERROR: Cannot open {port}: {e}", file=sys.stderr)
            sys.exit(1)
        try:
            resp = printer._transceive(Cmd.CONNECT, b'\x01')
            if resp and resp[0] == 3:
                printer.get_printer_status_data()
            printer.set_auto_shutdown_time(4)
            printer.send_oneway(Cmd.HEARTBEAT, bytes([1]))
            print(f"Keepalive: {port} ok")
        finally:
            printer.close()
        return

    # ── detect-label ──────────────────────────────────────────────────────────
    if args.detect_label:
        port = args.port if args.port else find_niimbot_port()
        if not port:
            print("ERROR: Niimbot not found. Use --port COM3.", file=sys.stderr)
            sys.exit(1)
        printer = NiimbotPrinter(port)
        try:
            print(f"Port: {port}")
            info = printer.get_info()
            print(f"GET_INFO  (0x40): {info.hex() if info else 'no response'}")
            label = printer.get_label_info()
            print(f"GET_LABEL (0x1A): {label.hex() if label else 'no response'}")
            if label and len(label) >= 4:
                # Try to parse — format varies by model, show raw values
                print(f"  raw bytes: {' '.join(f'{b:02x}' for b in label)}")
                print(f"  as uint16 pairs: {list(int.from_bytes(label[i:i+2], 'big') for i in range(0, len(label)-1, 2))}")
        finally:
            printer.close()
        return

    if not args.test and not args.filename:
        parser.print_help()
        sys.exit(1)

    # ── Resolve port ──────────────────────────────────────────────────────────
    port = args.port if args.port else find_niimbot_port()
    if not port:
        print("ERROR: Niimbot not found. Use --port COM3 or check --list-ports.", file=sys.stderr)
        sys.exit(1)
    print(f"Port   : {port}")

    # ── Process image ─────────────────────────────────────────────────────────
    if args.test:
        img = generate_test_image(args.width, args.height)
        w, h = img.size
        print(f"Image  : (test label)")
        print(f"Label  : {args.width}x{args.height}mm = {w}x{h} dots")
        print(f"Print  : density={args.density} copies={args.copies}")
    else:
        try:
            img = process_image(
                args.filename,
                width_mm   = args.width,
                height_mm  = args.height,
                brightness = args.brightness,
                contrast   = args.contrast,
                threshold  = args.threshold,
                dither     = not args.no_dither,
                rotate     = args.rotate,
                fit_mode   = args.fit,
            )
        except FileNotFoundError:
            print(f"ERROR: File not found: {args.filename}", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"ERROR opening image: {e}", file=sys.stderr)
            sys.exit(1)

        w, h = img.size
        print(f"Image  : {args.filename}")
        print(f"Label  : {args.width}x{args.height}mm = {w}x{h} dots")
        print(f"Filter : brightness={args.brightness} contrast={args.contrast} "
              f"dither={'Floyd-Steinberg' if not args.no_dither else f'threshold({args.threshold})'} "
              f"rotate={args.rotate} fit={args.fit}")
        print(f"Print  : density={args.density} copies={args.copies}")

    # ── Save debug image ──────────────────────────────────────────────────────
    if args.save_debug:
        img.convert("RGB").save(args.save_debug)
        print(f"Debug  : processed image saved to {args.save_debug}")

    # ── Connect and print ─────────────────────────────────────────────────────
    printer = None
    try:
        printer = NiimbotPrinter(port)
        info = printer.get_info()
        print(f"Printer: connected ({info.hex() if info else 'no info'})")
        printer.print_image(img, density=args.density, copies=args.copies)
        print("Done.")

    except serial.SerialException as e:
        print(f"ERROR: Cannot open {port}: {e}", file=sys.stderr)
        print("  -> Close Niimbot Label app if it is open (port conflict).", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if printer:
            printer.close()


if __name__ == "__main__":
    main()
