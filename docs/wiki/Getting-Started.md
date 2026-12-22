# Getting started

## What you need

- A Raspberry Pi 5 (4 GB is enough) with its Active Cooler and a good USB-C supply, running
  Raspberry Pi OS Trixie, 64-bit, Desktop.
- For the rail logger: a UNI-T UT61E meter, its UT-D02 optical cable and a PL-2303 USB-RS232 adapter.
- Optional, one module at a time: a 7-inch touch screen, an XGecu T48 programmer, a USB barcode
  scanner, an FX2 logic analyzer (a Saleae Logic clone that sigrok supports), a USB IDE/SATA dock, and
  an external drive for disk images.

You don't need all of it. Each module works on its own.

## Install

Everything installs from a checkout of the repository, with one script:

```bash
git clone https://github.com/digitalunconciousness/Gatbox.git ~/gatbox
```

```bash
cd ~/gatbox
```

```bash
bash bootstrap/gatbox-bootstrap.sh --check
```

`--check` needs no root and changes nothing. It lists what a run would change. Then run it for real:

```bash
sudo bash bootstrap/gatbox-bootstrap.sh
```

Run it again any time the checkout changes. A second run changes only what's different, and once
everything is installed it needs no internet. It leaves the desktop alone.

To get the fallback hotspot (a network called GATBOX, up only when no known Wi-Fi shows up about a
minute after boot), pass a password of at least 8 characters:

```bash
sudo GATBOX_AP_PSK='your-password-here' bash bootstrap/gatbox-bootstrap.sh
```

## First boot

- The 7-inch screen opens the dashboard by itself.
- A phone on the same network reaches the same pages at the Pi's address, port 80. On the hotspot,
  the Pi is the network's gateway: the address your phone shows as the router.
- Plug the meter in, set its dial, and the logger starts a session on its own. The METER tab shows
  the live reading.

Next: [the dashboard](The-Dashboard).
