# MiSTer SDCard Studio 2.9 RC1

Prepare, clone, back up or restore MiSTer SD cards on a Mac. Work with one card or up to eight at once.

**Source prerelease · Build 37 · Apple Silicon · macOS 14+ · Xcode**

[**Download RC1 source ZIP**](https://github.com/RetroShopPT/MiSTer-SDCard-Studio/archive/refs/tags/v2.9.0-rc.1.zip) · [English manual](Guide-EN.md) · [Manual em português](README.pt-PT.md) · [Release notes](https://github.com/RetroShopPT/MiSTer-SDCard-Studio/releases/tag/v2.9.0-rc.1)

1. Install Xcode and unzip the source. Open **Validar-e-Instalar.command** to run the tests and build a separate, locally signed **MiSTer SDCard Studio 2.9 RC1** in `~/Applications`. For a test build without installation, run `/bin/bash Validar-e-Instalar.command --test-only` in the project folder.
2. Start with a spare card. Check the reader, card name and capacity. Choose **Verify without writing** to check the source or **Eject** to remove the card safely.
3. For a fresh MiSTer installation, choose **Single Card → Mr. Fusion**.

**Formatting, preparing, restoring and cloning erase the target.** Keep a separate backup. Physical card and DE10-Nano boot tests are still pending for this build.

![Multi Card with four simulated cards in version 2.8](docs/Multi-EN.png)

[Control verification](Guide-EN.md#change-verification-while-copying) · [Eject a card](Guide-EN.md#eject-a-card) · [exFAT error −69673](Guide-EN.md#exfat-verification-error-69673) · [Tutorial for 2.8](https://ultimatemister.com/tutorials/mister-sdcard-studio/?studio=28036)
