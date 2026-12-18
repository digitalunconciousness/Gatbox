# SegaSonic ROM board: read IC8, burn IC9 and IC17 (runbook for the laptop agent)

For a Claude agent on the owner's laptop that can `ssh gatbox`. The owner is at the bench with the T48 and the 7" screen.
Read all of this before the first command. Do the parts in order and stop at every **STOP**.

**Update (IC8 read, IC17 profile complete).** IC8 was read on the T48 on 2026-12-17, two jobs, identical, SHA-256 `a2933f98…`:
the board's own conversion IC8, not MAME's stock chip. This board is a desuicided conversion, so IC17 does **not** get MAME's
`epr-15787c.ic17`. Its profile `segasonic-ic17` is now complete: `as-read`, expecting only the repaired image's SHA-256
`2850d4f23d0ade3104a7a82e3b412752f7d542f190e52816b4d42a54818c1a2b` (131072 bytes, CRC32 82B00210). That image is already on the
Pi as `_images/IC17-fixup-a-v1-cc74.bin`, read-only. So for IC17: skip Parts 2 and 3, copy nothing in Part 5, and pick that
image in Part 7. Parts 4 (the install), 6 (IC9), 7 and 8 stand.

**Update (IC8).** IC8's original has bent pins, so it gets a new chip too: Part 7b. Like IC17, it is the conversion's chip, so
its image is the owner's own read of it (SHA-256 `a2933f98…`), already in the archive: copy nothing. Its profile
`segasonic-ic8` shares the part `AM27C1024@DIP40` with IC17's, so the 7" asks **WHICH BURN PROFILE?** for both, and each
profile refuses the other's image. The profile assumes the blank is another AMD AM27C1024: if the owner's blank is any other
part, the burn is refused; report its part name and stop.

## What the job is

The board is a Sega System 32 ROM board (MAME's `sonic` set; MAME's comment calls it ROM BD 837-8393-01). Its four program
chips are out of their sockets:

| Socket | Chip | MAME file | Size | SHA-1 (MAME 0.276) | Tonight |
|---|---|---|---|---|---|
| IC17 | EPR-15787C (ST, 40 pin) | `epr-15787c.ic17` (stock; not this board's: the update above) | 131072 | `8f173cd5c7c817dcccdcad9be5781cfaa081d73e` | burn a new chip: AMD AM27C1024-150DC, the repaired image |
| IC8 | EPR-15786C (ST, 40 pin) | `epr-15786c.ic8` (stock; not this board's) | 131072 | `8020e734704a8f989919ee5ad92f70035de717f0` | read (done 2026-12-17); bent pins: burn a new chip with that read (Part 7b) |
| IC18 | EPR-15781C | `epr-15781c.ic18` | 262144 | `9f524012a7adbc71737f90fc556f0ce9adc2bcf8` | nothing (read and matched in September) |
| IC9 | EPR-15780C (TI TMS27C020, 32 pin) | `epr-15780c.ic9` | 262144 | `54582c0d5977649a38fc3a2c0fe4d7b1959abc76` | burn a new chip: AMD AM27C020-120DC (the original has a pin broken off) |

Both new chips are windowed AMD EPROMs the owner verified blank.

- **IC9** goes onto `AM27C020@DIP32`, the part this T48 burned and verified on 2026-09-29 (EPR-15781C, IC9's twin). Its burn
  profile `segasonic-ic9` is complete.
- **IC17** goes onto `AM27C1024@DIP40`, 16 bits wide. Its profile `segasonic-ic17` has adapter `none` but no `byte_order`
  yet, so every IC17 burn is refused until it has one. MAME loads IC8 and IC17 the same way (`ROM_LOAD_x4`, the same chip
  family), so the IC8 read settles IC17's byte order.

The software: `gatbox-dump` does every chip job, and the dashboard's DUMP tab drives it. Since the IC17 safety work
(PR #125, merged 2026-12-17), a burn needs:

- a complete burn profile for the part (`data/gatbox-burn-profiles.json`);
- an image whose SHA-1 is the one MAME lists for the profile's ROM;
- the T48 on firmware 00.1.32;
- a BLANK CHECK that passed less than 5 minutes before;
- a 3 s hold on the Pi's own screen;
- the chip read all 0xFF before the write.

The burn then verifies with minipro and with 2 read-backs. Every job leaves a run folder in `/srv/gatbox/roms/_runs/`.

The PR that brings these profiles is "Burn profiles for SegaSonic IC9 and IC17" on branch
`claude/ic9-burn-profile-179756066824403`. Until it is merged and installed, the Pi has neither profile.

## Who does what

The **owner** does everything with her hands, plus every hardware write:

- seating chips in the T48;
- pressing DUMP, BLANK CHECK and the hold on the 7";
- `sudo`;
- merging the PR;
- the board's power.

**You** check, copy files, watch and report. You may:

- run read-only commands on the Pi;
- run `git pull --ff-only` in `~/gatbox` and `bash bootstrap/gatbox-bootstrap.sh --check` (no root);
- copy the two ROM images into `/srv/gatbox/roms/_images/`;
- add a run event with `gatbox-dump --note` when the owner tells you a result.

## Never

- **No `sudo`.** The owner runs the install herself.
- **No hardware writes.** Don't arm a burn, don't run `gatbox-dump --burn`, don't POST to `/api/burn` or
  `/api/burn/blank`, and don't run minipro with `-w`, `-E`, `-F`, `-b` or `-r`. Only `-q t48 -L` and `-q t48 -d` are
  allowed: they read minipro's own list and never touch the T48.
- **Don't touch the logger.** Nothing opens `/dev/gatbox-dmm`, and `gatbox-raillog` must stay running.
- **No hand changes on the Pi.** Don't edit anything under `/usr/local`, `/etc`, `/boot` or `/var/lib`. Don't edit and don't
  push from `~/gatbox`. A profile change goes into the repo, through a PR, and onto the Pi with the bootstrap.
- **No ROM downloads.** Don't download a ROM image from the web. The images come from the owner's own MAME `sonic` set.
- **Nothing private goes public.** Keep ROM files, serial numbers, usernames, addresses and device codes out of git and out
  of any public text. The repo is public.
- **Don't retry a stop.** When a job stops, report its error and hint word for word, and wait for the owner.

## Part 1. Look (read-only)

```bash
ssh gatbox 'cd ~/gatbox && git status --short && git rev-parse --abbrev-ref HEAD && git log --oneline -1'
```

If the checkout has local changes, or isn't on `main`: **STOP** and tell the owner.

```bash
ssh gatbox 'systemctl is-active gatbox-raillog gatbox-web; systemctl is-active gatbox-dump.service; ls /var/spool/gatbox-dump/'
```

You want `active active` for the first two. `gatbox-dump.service` should be `inactive`, with no `request.json` in the spool:
no chip job running. If a job is running, wait for it to end.

```bash
ssh gatbox 'lsusb | grep -i a466:0a53; id -nG | tr " " "\n" | grep -x gatbox-dump; grep -c T48_FIRMWARE /usr/local/bin/gatbox-dump'
```

- The first line is the T48. If nothing prints, it isn't connected: tell the owner.
- `gatbox-dump` means this login may write the archive. If it's missing, tell the owner: her user needs a new login after the
  bootstrap added the group.
- The count tells you whether PR #125 is installed: 0 = not installed yet, more = installed. Note it for the report.

## Part 2. Read IC8 (the owner, on the 7")

A read is not a hardware write, and it works on whatever is installed now. Do it first: its result goes into the PR before
the one install.

Tell the owner:

1. Seat **EPR-15786C (IC8)** in the T48, notch toward the lever, lever down.
2. On the 7": **DUMP → READ**. If the machine is set to SegaSonic, tap **WHICH CHIP? (MAME's list)** → `epr-15786c.ic8`.
3. **1 · PART**: the 27C1024 tile → `M27C1024@DIP40`. This is ST's part, chip ID 0x20 0x8C. `AM27C1024@DIP40` is AMD's
   (ID 0x01), so the ST chip fails its ID check.
4. **2 · LABEL**: `EPR-15786C`.
5. **3 · DUMP**.

Before she starts, confirm the part name off the Pi (rule 12):

```bash
ssh gatbox 'minipro -q t48 -L M27C1024'
```

`M27C1024@DIP40` must be in the list. If it isn't: **STOP** and report.

Watch the job:

```bash
ssh gatbox 'journalctl -u gatbox-dump.service -f -n 0'
```

Read the result when it ends:

```bash
ssh gatbox 'curl -s http://127.0.0.1/api/dump'
```

**If the job stops** with "Invalid Chip ID … (SOMEPART@DIP40)": minipro names the part it found. Tell the owner and let her
read again with that part. Never pick "READ ANYWAY" without her say-so.

**If the read finishes**, read the dump's `romident` and `byte_order_seen`. The second exists only once #125 is installed.

| What the dump says | IC17's byte order |
|---|---|
| `MATCH: sonic/epr-15786c.ic8` (or `byte_order_seen: as-read`) | `as-read` |
| `byte_order_seen: swapped`, MAME knows it as `sonic/epr-15786c.ic8` | `swapped` |
| NO MATCH, and no `byte_order_seen` (older software) | test the swapped order yourself (below) |
| NO MATCH either way | **STOP.** IC8 may be bad, or another revision. Report the SHA-1. No byte order tonight. |

To test the swapped order by hand (read-only): the dump's archive path is in the result.

```bash
ssh gatbox 'python3 -c "import hashlib,sys; d=bytearray(open(sys.argv[1],\"rb\").read()); d[0::2],d[1::2]=d[1::2],d[0::2]; print(hashlib.sha1(d).hexdigest())" /srv/gatbox/roms/SLUG/EPR-15786C_XXXXXXXX.bin'
```

If that prints `8020e734704a8f989919ee5ad92f70035de717f0`, the order is `swapped`.

Optional, if the owner wants it: read the old IC17 the same way (label `EPR-15787C`). A NO MATCH shows it was the faulty
chip. Its record goes in the archive beside IC8's.

## Part 3. The byte order into the PR

Tell the owner the byte order and the IC8 dump's SHA-1. The change is one value in `data/gatbox-burn-profiles.json`, under
`segasonic-ic17`:

```json
"byte_order": "as-read",
```

(or `"swapped"`). Add one sentence to that profile's `why` too: the date, "IC8 read", its SHA-1 and the order. The tests
follow the value by themselves. Nothing else changes.

The owner sends it to the cloud session that opened the PR, which commits it. If she asks **you** to make it instead:

- work in a checkout on the laptop, never in the Pi's `~/gatbox`;
- use the PR's branch;
- `python3 tests/test-dump.py` must print `0 failed`;
- `scripts/privacy_check.sh origin/main..HEAD` must be clean;
- commit with `TZ=UTC git commit`, as the repo's other commits do, then push.

Then the owner merges the PR.

If the byte order can't wait: she can merge the PR without it, do Parts 4 to 6 (IC9), and come back to IC17 after a second
PR and a second install.

## Part 4. Install (the owner runs `sudo`)

```bash
ssh gatbox 'cd ~/gatbox && git pull --ff-only && git log --oneline -1'
```

```bash
ssh gatbox 'cd ~/gatbox && bash bootstrap/gatbox-bootstrap.sh --check'
```

Show the owner the whole `--check` output.

- **If it lists units, udev rules, `/boot/firmware` or `/etc` files: STOP** (hard rule 5). She reads the diff and decides.
- Merged work that isn't installed yet comes along too: PRIVACY, LOGIC v3, the IC17 rules, these profiles. None of them
  changes system config.

The owner runs, on the Pi:

```bash
cd ~/gatbox && sudo bash bootstrap/gatbox-bootstrap.sh
```

Then check:

```bash
ssh gatbox 'systemctl is-active gatbox-raillog gatbox-web; grep -c T48_FIRMWARE /usr/local/bin/gatbox-dump; curl -s http://127.0.0.1/api/burn/profiles'
```

You want:

- `active active`;
- a count above 0;
- `segasonic-ic9` complete;
- `segasonic-ic17` complete, if Part 3 went in.

If the logger isn't active: **STOP** and tell the owner at once (hard rule 3).

## Part 5. The two images into `_images/`

First see what the archive already holds:

```bash
ssh gatbox 'ls -l /srv/gatbox/roms/_images/ 2>/dev/null; sha1sum /srv/gatbox/roms/*/*.bin 2>/dev/null | grep -e 54582c0d -e 8f173cd5'
```

An image whose SHA-1 is already there needs no copy: skip it. If a file named `EPR-15780C.bin` or `EPR-15787C.bin` is already
in `_images/` with another SHA-1: **STOP**. Never replace a file in the archive.

The images come from the owner's MAME `sonic` set on the laptop. Ask her for its path, usually a `sonic.zip`. Extract into
a new empty folder and check before anything leaves the laptop:

```bash
W=$(mktemp -d) && cd "$W"
unzip -p /PATH/TO/sonic.zip epr-15780c.ic9 > EPR-15780C.bin
sha1sum EPR-15780C.bin; wc -c EPR-15780C.bin
```

It must be 262144 bytes, SHA-1 `54582c0d5977649a38fc3a2c0fe4d7b1959abc76`. Anything else: **STOP**. The burn refuses it anyway.
IC17's image is already on the Pi (the update at the top): copy nothing for it.

Copy and place it. No `sudo` is needed: the archive's group is `gatbox-dump` and the folder is setgid.

```bash
scp EPR-15780C.bin gatbox:/tmp/
ssh gatbox 'test -d /srv/gatbox/roms/_images || install -d -m 2775 /srv/gatbox/roms/_images; install -m 0444 /tmp/EPR-15780C.bin /srv/gatbox/roms/_images/ && rm /tmp/EPR-15780C.bin && ls -l /srv/gatbox/roms/_images/ && sha256sum /srv/gatbox/roms/_images/*.bin'
ssh gatbox 'curl -s http://127.0.0.1/api/burn/images'
```

`EPR-15780C.bin` and `IC17-fixup-a-v1-cc74.bin` must both be listed, the second with SHA-256 `2850d4f2…1a2b`. Delete the laptop's temporary folder: `rm -r "$W"`.

## Part 6. Burn IC9 (the owner, on the 7")

Tell the owner:

1. Seat the blank **AM27C020-120DC** (32 pin) in the T48 the way IC18's chip sat in September, notch toward the lever,
   lever down.
2. **DUMP → BURN → 1 · IMAGE → PICK AN IMAGE (the archive, _images/)** → `EPR-15780C.bin`.
3. **2 · PART**: `AM27C020@DIP32`. The profile line must read `segasonic-ic9`. If it says NOT COMPLETE: **STOP**.
4. The RUN row: **OPERATOR**, and **BOARD REV** as printed on the board. **VIDEO** too, if she is filming.
5. **3 · BLANK CHECK**.
6. Within 5 minutes: **HOLD 3 S TO BURN EPR-15780C.bin → AM27C020@DIP32**.
7. Wait for **VERIFIED**.
8. Put an opaque label over the window. UV light erases these chips.

Watch it with `journalctl -u gatbox-dump.service -f -n 0`. Then read the burn's line:

```bash
ssh gatbox 'tail -1 /srv/gatbox/roms/burns.jsonl'
```

It must show:

- `state` `verified`;
- `profile` `segasonic-ic9`;
- firmware `00.1.32`;
- a `sha256`;
- a `preimage_sha256`, the all-0xFF hash;
- two `readback_sha256` equal to the image's;
- every `expected` check `ok`.

Note the run folder's name for Part 8.

If it stops: report the error and hint word for word. If it says the chip was written, the chip may be partly programmed.
Nothing is retried without the owner.

## Part 7. Burn IC17 (the owner, on the 7")

Only when `/api/burn/profiles` shows `segasonic-ic17` complete, expecting SHA-256 `2850d4f2…` (installed from main).

One thing for the owner to decide before the hold:

- minipro programs `AM27C1024@DIP40` at VPP 13 V and VDD 6.5 V (its `-d` output, 2026-12-17). The chip is marked
  "12.75V PGM".
- minipro's `AM27C020@DIP32` entry carries the same voltage code (`0x5070`), and that part burned and verified at it on
  2026-09-29.
- The AMD datasheet's VPP range settles it. Check the code on the Pi:

  ```bash
  ssh gatbox 'minipro -q t48 -d AM27C1024@DIP40; minipro -q t48 -d AM27C020@DIP32'
  ```

  Both must say the same VPP and VDD. Show her both outputs.

Then tell the owner:

1. Seat the blank **AM27C1024-150DC** (40 pin, fills the socket), notch toward the lever, lever down.
2. **DUMP → BURN → 1 · IMAGE** → `IC17-fixup-a-v1-cc74.bin`.
3. **2 · PART**: `AM27C1024@DIP40`, then **PICK A PROFILE (2) → WHICH BURN PROFILE?** → `segasonic-ic17`. The profile line must
   read `PROFILE segasonic-ic17`.
4. The RUN row as before.
5. **3 · BLANK CHECK**.
6. Within 5 minutes: **HOLD 3 S TO BURN IC17-fixup-a-v1-cc74.bin → AM27C1024@DIP40**.
7. Wait for **VERIFIED**.
8. Put an opaque label over the window.

Check `tail -1 /srv/gatbox/roms/burns.jsonl` as in Part 6, with `profile` `segasonic-ic17`.

## Part 7b. Burn IC8 (the owner, on the 7")

Only when `/api/burn/profiles` shows `segasonic-ic8` complete, expecting SHA-256 `a2933f98…`. IC8 needs its own blank 40-pin
chip: the AM27C1024 from the photos goes to IC17.

Find the image (the read of 2026-12-17) in the archive, read-only:

```bash
ssh gatbox 'sha256sum /srv/gatbox/roms/*/*.bin 2>/dev/null | grep a2933f98d4869b349ec813af9c07646c614bb5ab429bf81f80aa5c40476e09ea'
```

If it prints nothing: **STOP** and report.

The original has bent pins, so check that read before it becomes the master. A pin with no contact gives two identical reads
that are both wrong.

First, the read's sidecar (the `.json` beside the `.bin`) must say `"pin_check": "ok"`. "not supported for this part" means
minipro couldn't check, so the next check carries the weight:

```bash
ssh gatbox 'python3 - /srv/gatbox/roms/SLUG/EPR-15786C_XXXXXXXX.bin' <<'EOF'
import sys
d = open(sys.argv[1], "rb").read()
w = [d[i] | d[i + 1] << 8 for i in range(0, len(d), 2)]
o, a = 0, 0xFFFF
for x in w:
    o, a = o | x, a & x
print("data bits never 1:", [b for b in range(16) if not (o >> b) & 1])
print("data bits never 0:", [b for b in range(16) if (a >> b) & 1])
n = len(w)
print("address lines that change nothing:", [k for k in range(16) if (1 << k) < n and all(w[i] == w[i ^ (1 << k)] for i in range(n))])
EOF
```

All three lists must be empty. A data bit stuck at 0 or 1 is a data pin with no contact. An address line that changes nothing
(the image repeats across it) is an address pin with no contact. Either one: **STOP**, show the owner, and burn nothing. She
straightens the pins and reads IC8 again.

Then tell the owner:

1. Seat the blank 40-pin chip, notch toward the lever, lever down.
2. **DUMP → BURN → 1 · IMAGE** → the file the first command printed.
3. **2 · PART**: `AM27C1024@DIP40`, then **PICK A PROFILE (2) → WHICH BURN PROFILE?** → `segasonic-ic8`. The profile line must
   read `PROFILE segasonic-ic8`.
4. The RUN row as before.
5. **3 · BLANK CHECK**.
6. Within 5 minutes: **HOLD 3 S TO BURN** that file **→ AM27C1024@DIP40**.
7. Wait for **VERIFIED**.
8. Put an opaque label over the window.

Check `tail -1 /srv/gatbox/roms/burns.jsonl` as in Part 6, with `profile` `segasonic-ic8`.

If it stops with "the image isn't the one profile segasonic-ic17 expects": the picked file's SHA-256 isn't `2850d4f2…1a2b`.
**STOP** and report. Never change the file or the profile to make it pass.

## Part 8. Fit and power (the owner)

The owner:

1. Fits all four program chips: the new IC17, the new IC8, the original IC18, the new IC9. Each one notch the way the
   board's silkscreen shows.
2. Powers the cabinet herself. Nothing in GATBOX switches a board on (hard rule 8).
3. Notes POWER-ON (does the game boot) and WARM RESET (does it come back).

She taps the result on the 7", in each burn's run panel: **POWER-ON WORKS / FAILS**, **WARM RESET WORKS / FAILS**, **NOTE**.
One power-on tests every new chip, so the same result goes on each burn's run.

If she tells you the result instead, add it yourself. `umask 0007` keeps the file writable by the job's group:

```bash
ssh gatbox 'umask 0007; gatbox-dump --note RUN_NAME --event power-on --result works --notes "her words"'
```

Use `--event warm-reset` for the reset and `--event note` for words alone. `RUN_NAME` is the folder name in
`/srv/gatbox/roms/_runs/`.

## Part 9. Report to the owner

A short list:

- the IC8 dump: SHA-1, MATCH or not, the byte order;
- what the install brought, from `--check`;
- each burn: VERIFIED or the stop's words, and its run folder;
- POWER-ON and WARM RESET;
- anything you skipped, and why.

Her BRINGUP checklist (the IC17 item, IC9 and IC17 lines) gets ticked in the repo by a PR, only if she asks.
