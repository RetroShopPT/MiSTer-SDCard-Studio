# MiSTer SDCard Studio 3.2.1

**Public source preview · Build 25 · Apple Silicon · macOS 14+**

Prepare, format, verify, back up, restore and clone MiSTer SD cards. This public Stable-series source preview includes the maintenance corrections and Sparkle 2.10.1. The separate private Beta/Alpha/Experimental branches are not included. No public Update All, Insert Coin or Fusion modules are enabled or distributed here; use the official MiSTer tools.

[Interactive manual (EN / PT-PT)](https://ultimatemister.com/tutorials/mister-sdcard-studio/) · [English guide](Guide-EN.md) · [Guia em português](README.pt-PT.md) · [Public releases](https://github.com/RetroShopPT/MiSTer-SDCard-Studio/releases)

## Build on your Mac

Install Xcode with its macOS SDK and command-line tools. Extract the source archive, then in Terminal at the extracted folder run:

```sh
/bin/bash ./Build-Public.command
```

This creates a temporary local build, compiles the native transfer helper and seals its hashes, runs synthetic tests and verifies the local signature. It does not install the application or write to a card. Open the reported app only after reading the safety instructions. The local build is not Developer ID notarized. Do not treat this source preview as a production-certified release.

## Important

- Back up your original SD card. Formatting, preparation, restore and cloning erase the confirmed destination.
- Confirm the reader, capacity, disk number and source before writing. Retain full verification and wait for ejection. Test the prepared card on the MiSTer.
- Sparkle 2.10.1 is integrated, but signed Stable feed provisioning and live update/restart qualification are pending. Automatic updates are disabled. Keep using the release index until that channel is ready.
- Machine-specific volume exclusions, private binaries, catalogues, SD contents, credentials and signing keys are not distributed. The public build optionally preserves existing local exclusions from trusted older Studio installations.

Production Studio by UltimateMiSTer.com · Developed by Ricardo Saraiva.

