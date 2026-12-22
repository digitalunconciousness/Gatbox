<!-- Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE. -->
# Build: the logic analyzer (LOGIC)

**What it does.** An 8-line logic analyzer on GATBOX's USB. LOGIC (the ninth tab) captures a board's digital lines,
checks them against a preset (an ADC's handshake, a bus, a sync line), reads values off a bus, and compares a capture
with a known-good one. Every capture is filed under its machine, and opens in PulseView. `docs/modules/logic.md` says
what LOGIC does and doesn't do, against PulseView and Saleae Logic.

| | |
|---|---|
| **Cost** | $19.99 paid (the owner's word, 2026-12-22). The same listing showed $12.67 on 2026-12-10. |
| **Level** | 1: no soldering, nothing to print or flash. sigrok loads the analyzer's firmware into its RAM each time it is plugged in; that isn't a hardware write (CLAUDE.md rule 6). |
| **Time** | Not measured yet: the owner times it when she follows this doc (LOGIC v4's Task 0 B). |
| **Tools** | None. A meter (the UT61E) for the one step that checks a pin's voltage first. |
| **First** | A Pi with GATBOX installed (`bootstrap/gatbox-bootstrap.sh` installs sigrok-cli, the fx2lafw firmware and the job), or a laptop with sigrok-cli and `tools/gatbox-logic-desk`. |

**Photos: still to come.** The analyzer, its pin sticker, the hooks on a board and the setup are the owner's to take
(Task 0 B). Until they are in, this doc's definition-of-done box in `PHILOSOPHY.md` stays unticked. Before a photo is
committed, its metadata is stripped (`exiftool -all= FILE`: location, camera serial).

## Parts

| Part | Which | Alternate |
|---|---|---|
| Analyzer | hiBCTR "Logic Analyzer 24MHz, 8-Channel", from the Amazon listing the owner named. It is a Saleae Logic clone: USB `0925:3881` before and after its firmware loads (read on the Pi, 2026-12-07). Inputs TTL or 3.3 V, **5.25 V at most**. | Another FX2-based 8-channel analyzer that sigrok's fx2lafw driver supports: see "Alternates" below. |
| Leads and hook clips | The ones that came with it. | Any hook clips that fit 0.1" header pins. |
| USB cable | The one that came with it, or one that fits its socket. | |

### Alternates

From sigrok's own lists (https://sigrok.org/wiki/Fx2lafw, last edited 2024-02-14, and
https://sigrok.org/wiki/Supported_hardware), read 2026-12-22. Each one is an 8-channel FX2 analyzer at 24 MHz with the
same USB ID, `0925:3881`, so GATBOX sees it the same way. None of them has been tried on GATBOX, and sigrok's lists give
no prices, so no price is checked here.

- **EE Electronics ESLA100**: listed as a Saleae Logic clone, status 100 %.
- **Robomotic MiniLogic**: listed as a Saleae Logic clone.
- **Saleae Logic** (the original the clones copy): listed as the original product.

sigrok's fx2lafw page says every device on it uses a 24 MHz crystal and reads its 8 lines on the FX2's port B.

## Steps

Each step ends in a check. Don't go on until the check passes.

### 1. Plug it in

> **CAUTION:** The MEGA4's plug is rigid and sits on the board itself. Pushing on the MEGA4 flexes the Pi's last good
> USB 3 port. Hold the MEGA4 still while you plug a cable into it.

1. Connect the analyzer to a free port on the MEGA4 (USB layout: CLAUDE.md). On a laptop, any USB port.
2. On the Pi, run `lsusb`.

**Check:** a line shows `0925:3881`. If it doesn't, try another cable, then another port.

### 2. SCAN

1. On the 7" (or a phone), open LOGIC and push SCAN. The first scan after plugging in loads the firmware, and takes a
   few seconds longer.

**Check:** SCAN says READY. If it says the firmware is missing, the bootstrap didn't install `sigrok-firmware-fx2lafw`:
run it again. If it says the analyzer is busy, wait for the other LOGIC job to end.

### 3. CLIP CHECK on the Pi's own test signal

This proves that the sticker's input 1 is the line GATBOX calls input 1, with nothing but the Pi itself on the hooks.

> **CAUTION:** Use header pins 9 and 11 only. Pins 2 and 4 are 5 V, and 5 V on a GPIO pin can damage the Pi
> (CLAUDE.md rule 7).

1. Clip the analyzer's GND hook on header pin 9 (GND).
2. Clip input 1 on header pin 11 (GPIO17, which nothing else uses: BRINGUP, the MARK button's pin).
3. In a terminal on the Pi, start a 50 Hz square wave on GPIO17:
   `python3 -c "from gpiozero import LED; from signal import pause; LED(17).blink(on_time=0.01, off_time=0.01); pause()"`
4. In LOGIC, push CLIP CHECK.
5. Move the hook from input 1 to input 8 and push CLIP CHECK again.
6. Stop the wave with Ctrl+C.

**Check:** the first CLIP CHECK shows input 1 MOVING, the second shows input 8 MOVING. The other inputs read HIGH: this
analyzer reads a loose hook HIGH, so HIGH on an unclipped input is normal.

### 4. A first capture

1. Leave input 1 on pin 11 and start the wave again.
2. In LOGIC, set RATE to 24 MHz and LENGTH to 2 s, then push CAPTURE.

**Check:** the capture is filed with no SHORT tag, and the waveform shows input 1 switching every 10 ms. A SHORT tag means
sigrok-cli stopped early: capture again, and if it keeps happening, use 16 MHz.

### 5. On a board

The hooks go on a board in a powered machine (the owner, 2026-12-22: "We used it from a powered machine"). The analyzer's
GND hook joins the board's ground to the Pi's through USB. This is the one exception to "nothing wired from the cabinet
to the Pi" (CLAUDE.md, `PHILOSOPHY.md` §4).

> **WARNING:** Clip the GND hook on the board's logic ground (its GND pin, or a ground test point) before any signal
> hook, and on nothing else. The GND hook is the Pi's ground once it is plugged in.

> **WARNING:** An input takes 5.25 V at most. Where a board has liquid damage, or you don't know what a pin carries,
> measure the pin to logic ground with the meter first.

> **WARNING:** The machine powers the board. GATBOX never powers a board under test (CLAUDE.md rule 8).

1. Turn the machine off. Clip GND on the board's logic ground.
2. Clip each input on its pin. A preset's clip note says which pin carries which signal on that chip.
3. Turn the machine on. Push CLIP CHECK.

**Check:** CLIP CHECK lights each line the preset expects to move. If one isn't, its "check this next" says what to
look at first (a loose hook reads HIGH whatever the line does).

## Done

- [x] Cost, level, tools, parts, and a check at each step.
- [ ] The time, measured (Task 0 B).
- [ ] Photos (Task 0 B).
- [ ] The warnings' words checked by the owner (v4a's PR).
