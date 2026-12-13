# MiSTer SDCard Studio 3.2.1 — Public source preview (Build 25)

Start with the [interactive, illustrated manual](https://ultimatemister.com/tutorials/mister-sdcard-studio/). Its earlier screenshots illustrate the established workflows, not the exact Build 25 interface.

## Build and first use

On an Apple Silicon Mac with macOS 14+ and Xcode, follow [README](README.md) to compile the source in a fresh folder. Open the locally built app. No signed installer is supplied. Sparkle 2.10.1 is embedded, but the signed Stable feed is disabled pending qualification.

## Choose a workflow

| Workflow | Safe route |
|---|---|
| Format | Select a spare target. Choose Quick or Full Format. Check identity and acknowledge erasure; verify and wait. |
| Prepare MiSTer | Choose a trusted folder/image or official Mr. Fusion. Verify without writing. Confirm the spare target, prepare with verification enabled, and boot on MiSTer. |
| Backup | Select the original in Backup; save IMG or IMG.GZ to a different drive. Wait for verification and retain checksums. |
| Restore | Select a trusted disk image and a spare target with enough sectors. Verify and confirm. The original partition layout is retained. |
| Clone & expand | Connect two readers, identify source and target, analyze without writing, confirm only the target for erasure, then verify and test. |
| Multi Card | Use a tested source, confirm each target, monitor each operation and wait for ejection separately. |

Do not disconnect during writes or verification. If you skip destination readback, the data has not been verified. A source check is not a destination check. If macOS reports exFAT error −69673, stop, close files, confirm the correct card, and use Disk Utility First Aid; do not rely on an unverified card. Always retain your original backup until a real cold boot succeeds.

## Application updates

Choose **Check for Updates…** only after tasks finish. The candidate reports that its signed channel is not configured. This is separate from MiSTer content updates. Use the official Downloader/Update All on MiSTer. The 3.3+ development modules are not included.

[Detailed interactive manual](https://ultimatemister.com/tutorials/mister-sdcard-studio/) · [Public releases](https://github.com/RetroShopPT/MiSTer-SDCard-Studio/releases)

