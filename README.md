# MiSTer SDCard Studio 2.8

Prepare SD cards for MiSTer FPGA, back up a working setup or move it to a larger card. This source preview runs on Apple Silicon Macs with macOS 14 or later.

[**Download source ZIP**](https://github.com/RetroShopPT/MiSTer-SDCard-Studio/archive/refs/tags/v2.8.0-build.36.zip) · [Tutorial](https://ultimatemister.com/tutorials/mister-sdcard-studio/?studio=28036) · [English manual](Guide-EN.md) · [Manual em português](README.pt-PT.md)

## Features

- **Single Card** — start a fresh installation with Mr. Fusion, restore a MiSTer backup or write a disk image.
- **Multi Card** — prepare up to eight cards at once and track each card’s progress.
- **Backup and Clone** — save a verified image on your Mac or copy a compatible installation to a larger card and use the extra space.
- **Verification** — check the source and destination without writing, then choose how to verify the written data.

**Preparing, restoring or cloning erases the destination card.** Check the target and keep a separate backup.

![MiSTer SDCard Studio managing four simulated cards](docs/Multi-EN.png)

## Technology

SwiftUI and AppKit power the Mac interface. A Python 3 engine handles disk operations and exFAT formatting. Studio uses SHA-256 checksums to verify every backup and, by default, to compare written data with the source.
