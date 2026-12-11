# MiSTer SDCard Studio v2.9.0 RC1 · Build 37 · User manual

**Production Studio by UltimateMiSTer.com**

[Overview](README.md) · [RC1 source ZIP](https://github.com/RetroShopPT/MiSTer-SDCard-Studio/archive/refs/tags/v2.9.0-rc.1.zip) · [Manual em português](README.pt-PT.md) · [Illustrated tutorial](https://ultimatemister.com/tutorials/mister-sdcard-studio/?studio=28036)

**Apple Silicon · macOS 14 or later · Xcode · English / Português / Español / Français**

For a fresh install, start with **Mr. Fusion**. To keep your setup and use the space on a larger card, choose **Clone**. To preserve the original card, make a verified **Backup** first.

> **Source prerelease for testing.** Screenshots and the web tutorial illustrate version 2.8. Formatting, installing, restoring and cloning replace the target’s existing partitions and files. Keep the original and a separate backup. Test on a spare card first. The screenshots and automated tests use simulated cards. See the [exFAT verification warning](#exfat-verification-error-69673) before formatting a card.

Studio v2.9 starts each session with **Quick Format** and **Verification → Full**. It skips the zero pass across the entire card and reads back the data it installs. **Old data may remain recoverable in unused sectors.**

![Single Card ready to write Mr. Fusion with Quick Format and Full verification selected in the Log header](docs/Fusion-Quick-EN.png)

*Before writing, check the two menus beside Log. The sunset header shows the app version next to the title.*

## What changed in RC1

- Studio discards an old check when it detects removal. A late scan can no longer clear a newer result.
- Only an explicit readback confirmation adds verified bytes to History. Stopping verification on the last block still reports any SHA-256 mismatch detected for that file.
- Before confirming a backup, Studio rechecks the saved checksum files and image metadata. If macOS reports −69673 after a standalone format, Studio checks the card and volume before retrying verification once.

## Find your workflow

| Goal | Where to start |
| --- | --- |
| [Choose a format and verification level](#choose-a-format-and-verification-level) | Log → Formatting and Verification |
| [Change verification while copying](#change-verification-while-copying) | Verification stage or the target card’s shield |
| [Leave a card empty](#leave-a-card-empty) | Single Card → Quick Format… or Full Format… |
| [Boot a fresh DE10-Nano](#boot-a-fresh-de10-nano) | Single Card → Mr. Fusion |
| [Save the original before you experiment](#save-the-original-before-you-experiment) | Backup → Create backup… |
| [Restore an image with one reader](#restore-an-image-with-one-reader) | Single Card → Disk Image |
| [Move from 128 GB to 256 GB](#move-from-128-gb-to-256-gb) | Clone → Analyze without writing |
| [Prepare a batch of up to eight cards](#prepare-a-batch-of-up-to-eight-cards) | Multi Card → Select the targets |

## Before the first write

1. Install Xcode, extract the ZIP and open **Validar-e-Instalar.command**. This builds a separate local app with the existing production volume exclusions. Building directly in Xcode uses an empty exclusion list. The project uses Python 3 from Apple’s developer tools. To test the build without installing, run `/bin/bash Validar-e-Instalar.command --test-only` from the unzipped folder. Use `--no-open` to install without launching. RC1 keeps a separate history and refuses to replace an existing RC1 installation.
2. Use the globe menu for **English, Português, Español or Français**. Disconnect unrelated drives. Start with a spare card, then confirm its reader, name, capacity and disk number.
3. In **Single Card**, insert a spare SD card. Studio selects the only eligible target and checks whether it can read the first 512 bytes. If you have more than one card, choose the target yourself. Always check the name, capacity, reader and disk number. After **Backup** or **Clone**, you may need to select the target again.
4. For installation or restore, **Verify without writing** checks the source and available capacity. Review the target under **Prepare card…**. Confirm with the red button or press Esc to cancel.

### What does the padlock mean?

![Two examples of the same toolbar. Read OK appears with a green check. Optional test appears with an orange padlock.](docs/Access-EN.png)

| Status | What to do |
| --- | --- |
| Green check · **Read OK** | Studio read the first sector. You can continue. This check does not establish write access. |
| Orange padlock · **Optional test** | Go straight to **Prepare card…**. Studio checks access under the same authorization before erasing anything. Choose the separate test only to diagnose permissions. |
| Red warning | Stop and [check permissions](#troubleshooting), the reader and the selected card before trying again. |

Inserting a card never starts a write. The automatic read runs without requesting administrator rights. Removing the card clears the result. Studio never saves your password.

**To avoid extra prompts**, skip the manual test and standalone format when installing MiSTer. Preparation already includes formatting. A manual test, a separate format or a new operation can trigger another macOS prompt.

This release includes the Xcode project and tests. Build it locally. There is no signed or notarized installer. Your disk images, production logs, games and signing credentials stay out of the repository.

## Choose a format and verification level

Use the **Formatting** and **Verification** menus beside **Log**. In a narrow window, look for the eraser and shield icons. These initial settings apply to all selected targets. Review them before confirming. Once the job starts, formatting stays locked. You can still [change the final readback for each card](#change-verification-while-copying).

**Formatting** controls what happens before Studio writes your data.

- **Quick Format** is the default. Studio skips the full-card zero pass. It recreates the partitions for a file-based installation or clone. For a disk image, it writes the image from the first sector and preserves the image’s partition layout.
- **Full Format** writes zeros to every logical sector before creating a volume or installing the contents. Select **Verification → Full** to read back and check those zeros as well.

| Verification | Install, restore or clone | Empty exFAT card | Read back zeros |
| --- | --- | --- | --- |
| **Full** (default) | Reads the files or image area back and compares SHA-256 checksums. | Checks the new exFAT volume. | Only with **Full Format**. |
| **Written data only** | Reads the same data back and compares SHA-256 checksums. | Checks the new exFAT volume. | No. |
| **Off** | Skips file or image readback. | Skips the exFAT file system check. | No. |

With **Quick Format**, the first two verification levels perform the same checks. To write and read back zeros across the entire logical capacity, choose **Full Format** and **Verification → Full**.

**Off** can leave write errors undetected. Studio still checks the source and card identity. It validates the partition layout it creates and always reads back the MBR and U-Boot for a file-based MiSTer installation or clone. A generic disk image supplies its own layout and boot data.

**Backup** always verifies the saved image with SHA-256. **Verify without writing** and **Analyze without writing** check the source and target before a write. Neither tests the card’s ability to retain new data.

## Change verification while copying

To finish a copy without waiting for a second pass, open **06 Verification** while **05 Copy** is active. Check the target name, capacity and disk number in the popover before confirming. The choice affects only that card and that operation.

- **Single Card** or **Clone** · Use the verification stage or the shield beside **Log**. The toolbar shows **Verification on** or **Data verification off**. In a narrow window, look for the shield and arrow.
- **Multi Card** · Click the shield on the individual card’s panel. The other cards keep their settings.
- **Disk Image** or **Mr. Fusion** · Use the verification stage or the shield while the image is being written. The step number can differ from a file copy.

![Controls for destination verification during a simulated copy](docs/Live-EN.png)

| When | Action | What happens |
| --- | --- | --- |
| Copying with verification on | **Skip verification** | Studio finishes writing and skips the destination readback. |
| Copying with verification off | **Verify after copying** | Studio will read the written files or image back and compare SHA-256 checksums. You can still change your mind while copying. |
| Reading the destination back | **Stop verification** | Studio ends the readback. You cannot resume it in this job. |

![Destination readback in progress on a simulated card](docs/Verify-EN.png)

**Wait for ejection.** Studio still runs the usual cleanup for a file copy or clone and ejects the destination. An image keeps its original contents and layout. The separate stop button cancels the entire operation on that card and can leave an incomplete copy.

If you skip or stop readback, **History** and the exported CSV show **Data not verified** and **0 verified bytes**, even if Studio had already checked part of the card. Keep the original until you have checked the result.

These controls change only the final data readback. The source, card identity and required boot checks still run. The original format and zero-pass settings stay fixed. **Backup** always verifies its saved image, and the standalone exFAT formatter uses the settings confirmed before it starts.

## Eject a card

In **Single Card**, click **⏏ Eject** at the top right of the card panel. It works after **Verify without writing** or a standalone format, and whenever the selected card is idle. In **Multi Card**, wait until all jobs finish, then click the eject icon on the specific card.

![Eject at the upper right after a successful source check](docs/Eject-EN.png)

Wait for **Ejected · safe to remove** before disconnecting. Ejecting does not check the files on the card or add a completed write to History. **Source verified** refers to the original files. If the reader is busy, keep the card connected, close open files and retry. If macOS takes too long to identify a disk, wait for the next scan or click **Refresh**. Studio never forces an ejection.

## Leave a card empty

Use this operation to create one empty exFAT volume named **MISTER_SD**, without a MiSTer bootloader. **Both Quick Format and Full Format leave the card mounted on the Mac when used as standalone operations.**

If your goal is to install, restore or clone, you can go straight to that workflow. Studio applies your chosen format during the operation and ejects the target at the end.

1. In **Single Card**, choose the **Target card**. You can leave the source blank. Keep backups on a different device. Studio blocks a target that contains the selected source.
2. Choose **Formatting** and **Verification** beside **Log**. The button at the lower left changes to **Quick Format…** or **Full Format…** to match your selection.
3. Click that button. Check the disk number, name, capacity and reader. **Every existing partition will be erased, including the boot partition.** Click **Erase and format**, then authenticate in macOS.
4. Studio creates an MBR partition table with one exFAT volume and checks its layout. It also checks the file system unless verification is **Off**. The final step is **Mount**. Wait for **Card formatted and mounted**.
5. To prepare the same card, leave it in the reader. Check that **MISTER_SD** is available as a target, choose a source and run **Verify without writing** before selecting **Prepare card…**. Writing requires a new confirmation.

> **Before removing the card or disconnecting the reader**, click **Eject** on the **MISTER_SD** panel and wait for confirmation. You can also eject it in Finder. A successful standalone format leaves the volume mounted and ready to use.

Formatting alone does not count towards the number of prepared cards.

### exFAT verification error 69673

After a standalone format, if macOS reports a busy volume (−69673), RC1 waits 1.5 seconds. It checks the card, UUID, partition and mount before retrying verification once. It never repeats the format.

> **If macOS again reports `-69673` (Unable to unmount volume for repair), the format is unverified.** The card can appear in Finder even though the file system check stopped. Wait for Studio to stop, close files and apps using the card, then run First Aid on the correct volume in Disk Utility. Keep verification enabled. If the check still fails, set the card aside. Eject it in Finder before disconnecting the reader.

![Studio reading back zeros on a simulated card with Full Format and Full verification](docs/Format-EN.png)

*The third step, **Read back**, is in progress in this simulation of Full Format with Full verification. The 100 blocks show overall progress.*

Writing and reading back zeros on a 128 GB card moves about 256 GB through the reader. The time estimate covers the current pass. A zero pass cannot guarantee forensic erasure of remapped flash cells or detect every fake-capacity card.

## Boot a fresh DE10-Nano

Start here for a new MiSTer installation. The Mac writes the installer and the DE10-Nano finishes the setup.

1. Choose **Mr. Fusion** and click **Download**. This version uses the official v2.10 archive. Studio checks the ZIP and the extracted image against the expected SHA-256 values.
2. Select a spare microSD and click **Verify without writing**. For the default installation, keep **Quick Format** and **Verification → Full** selected. Review the target under **Prepare card…**.
3. Click **Erase and install** and authorize the operation. With the default settings, Studio reads back the installer image and compares its SHA-256. Wait for ejection. With the DE10-Nano powered off, insert the microSD into the board’s own slot.
4. Power on and leave the board running while the installer expands the partition and installs MiSTer. Once the menu appears, connect to the network and run Downloader from Scripts to fetch updates.

![Single Card showing Mr. Fusion v2.10, the Test access button and the format verification stage](docs/Fusion-EN.png)

*This example shows the optional Full Format with Full verification. With Quick Format, Studio skips the zero pass and goes directly to writing the installer after the initial checks.*

For a compatible installation folder, ZIP or TAR.GZ, choose **MiSTer Backup**. Studio recreates and checks the boot partition and copies the files. With verification enabled, Studio remounts the data volume and compares each file’s SHA-256. It cleans selected macOS metadata on the target while preserving MiSTer’s hidden files.

## Save the original before you experiment

With one reader, start here. A full image preserves the partition table, boot data, files and free sectors. Verification is mandatory in **Backup** even if you previously selected **Off** for a write.

1. Select **Backup**, identify the original and choose **IMG.GZ** for compression or **IMG** for a raw image.
2. Click **Create backup…**. Give the file a new name on a different drive with enough free space. Allow room for the entire card plus 1 GiB.
3. Approve read access. The card can eject while Studio is still checking the saved image. Wait for **Backup verified** before using the file.

![Backup verified in MiSTer SDCard Studio with a compressed IMG.GZ file and the Use as source button](docs/Backup-EN.png)

*Use as source takes the verified backup to Single Card. You still choose a destination.*

Keep MiSTer.img.gz, MiSTer.img.gz.sha256 and MiSTer.img.sha256 together. For IMG, keep the image and its .sha256 file. Compression provides no encryption. An image can contain deleted files and private settings.

## Restore an image with one reader

Use this for an exact copy of the partition layout. For a larger data partition, use Clone with two readers.

1. Click **Use as source** after a backup or select **Disk Image** and choose a trusted whole-disk image. Keep the original SD card aside.
2. Insert a spare target with at least as many sectors as the original. Even two cards labelled 128 GB can differ in size. Run **Verify without writing**.
3. Review the target under **Prepare card…**, then choose **Erase and install**. Studio writes the image. If verification remains enabled, Studio reads the image area back for a SHA-256 comparison. Wait for ejection.

![The Disk Image source in Single Card as a MiSTer backup is written to the destination](docs/Restore-EN.png)

*Disk Image reproduces the source layout. The progress display separates writing from verification.*

Restoring a 128 GB card image to a 256 GB card keeps the old partition sizes. The extra space stays unallocated. Studio can stream IMG.GZ without creating a second full image on the Mac.

## Move from 128 GB to 256 GB

Use two readers to move a compatible MiSTer installation directly to a larger card and make the extra space available.

1. Connect the original first. In **Clone**, choose it as **Source card** on the left. It needs one mounted FAT or exFAT volume and a supported boot image.
2. Connect the new card. Choose it as **Target card** on the right. Confirm both readers and disk numbers before selecting **Analyze without writing**.
3. Review the file count, size, format and verification level. Select **Clone…** and **Erase and clone**. Studio formats the target, recreates and checks the boot data and sizes the exFAT partition to fit. With verification enabled, it remounts the data volume and checks the copied files against the original SHA-256 values.
4. After the target ejects, eject the source in Finder. Test the new card on the DE10-Nano. Open a familiar core, load a save and check the controller settings before reusing the original.

![Two SD readers in MiSTer SDCard Studio with a 128 GB source on the left and a 256 GB target on the right](docs/Clone-EN.png)

*The source on the left is read-only. The pink destination on the right will be erased.*

For a file-based clone, Studio checks MiSTer, menu.rbf, linux/linux.img, linux/zImage_dtb and linux/uboot.img. If the boot image is unsupported or you need custom partitions, keep the original and use a full image backup.

## Prepare a batch of up to eight cards

Test one card on the board before repeating a setup across a batch. Label identical readers so you can match each one to its panel.

1. Select **Multi Card** and the verified source. Connect the readers one at a time and select each intended destination.
2. Check the format and verification settings for the batch. Run **Verify without writing**. Click **Prepare** with the selected card count, then choose **Erase and install** only when every target on the list belongs to the batch.
3. Follow each card separately. Use its shield to change the final readback. Remove a card only when its own panel confirms ejection. A replacement requires its own confirmation and authorization.
4. Filter the log by disk if a card fails. Open **History** to see the format and verification level for each job or export a CSV. A completed write with skipped or interrupted readback adds zero bytes to **Verified data**.

![Multi Card tracking four individual SD cards through formatting, copying, verification and ejection](docs/Multi-EN.png)

*Four cards, four different stages. Wait for the ejection message on each panel before removing that card.*

A hub shares bandwidth across readers. Stopping a card after writing begins can leave it incomplete. Leave all other readers connected until their own operations finish.

## macOS disk access

The automatic check uses your existing permissions. For a manual test, backup or write, Studio requests macOS authorization for the selected devices and uses **authopen** to open each card. The Python engine runs under your account. The access test and backup request read access only. During **Full Format**, Studio keeps the same device open from the initial read through the zero pass and any selected readback. Close files using the card and eject it in Finder before changing readers.

See [Apple’s macOS privacy settings](https://support.apple.com/en-us/149699). Access to a folder alone can leave direct sector access blocked. Avoid granting broad permissions to interpreters or shells.

## Troubleshooting

### Why did macOS block direct access after I entered my password?

Administrator authentication and access to storage are separate. Check **System Settings → Privacy & Security → Files and Folders** for Removable Volumes. If direct access is still blocked, review **Full Disk Access**. This is a broad permission. Only grant it to a build of Studio you trust. The shield beside the read status helps locate the exact app in Finder. Once all jobs finish, quit, reopen and repeat the read test. A consistent Apple Development signing identity can help macOS recognise your build across updates. A successful read still does not prove write access.

### What if writing fails or the card is missing?

Check the adapter’s lock switch and the reader. If the volume is mounted, eject it in Finder before disconnecting. Reconnect, refresh the list and check the disk number again. If the access test still fails, keep the original safe and stop. A full format cannot fix a blocked permission.

### What do the coloured blocks mean?

The grid takes its cue from X-Copy on the Amiga. Each of the 100 blocks represents one percentage point of the operation. The ZX Spectrum stripe marks the active step. The log records details for each disk. Use **View → Typewriter effect** in the macOS menu bar to toggle the animation. **Copy** includes all available text immediately, even while the animation is running.

### Why does a finished job say “Ejected · data not verified”?

The final readback was switched off, skipped or interrupted. Ejection alone does not confirm that the files or image passed SHA-256 verification. For a standalone format with verification off, Studio skips the file system check and leaves the volume mounted. Eject it in Finder before disconnecting. Keep your original until you have checked the result. For future jobs, select **Full** or **Written data only** before confirming.

### Why is the verification selector locked?

The selector sets the default before you confirm. During copying or readback, use the [verification stage or shield](#change-verification-while-copying) for the current target. You cannot restart a stopped readback or change it during cleanup or ejection. Backup verification is mandatory.

### What if a checksum fails?

Keep the original. Verify the source, use a different reader or spare card and repeat verification. A successful hash check only confirms the bytes checked. Test a completed installation on your own DE10-Nano before relying on it.

## About MiSTer SDCard Studio

Open **MiSTer SDCard Studio → About MiSTer SDCard Studio** to check your version and build. If you have several copies on your Mac, look for **v2.9.0 RC1 · Build 37**. The credits read “Developed by Ricardo Saraiva”.

**Contact** · [sales@ultimatemister.com](mailto:sales@ultimatemister.com) · [WhatsApp](https://wa.me/351924314187) · [UltimateMiSTer.com](https://ultimatemister.com/)

## Supported sources and development

- **Mr. Fusion** uses the pinned official DE10-Nano v2.10 ZIP. Both the archive and the unpacked 120 MiB image are checked.
- **MiSTer Backup** accepts a folder, ZIP or TAR.GZ. The supported linux/uboot.img is 515,141 bytes with SHA-256 `e2d46cf9fe1ec40ca2c9c7409870249f267e06f70e5736dc6d30b4e21fe62a64`.
- **Disk Image** supports whole-disk IMG, RAW and ISO files, including GZ, XZ and single-image ZIP. Image compatibility with the DE10-Nano depends on the image contents.
- **Quick Format** and **Full Format** are built into Studio. Standalone formatting creates an empty exFAT volume and has no dependency on the SD Association’s formatter.

The SwiftUI front end verifies the Python engine against `Seal.swift`. If you change `tools.py`, review your changes, test them and update that constant with the output of `shasum -a 256 tools.py` before building. The automated tests use simulated devices and temporary files. They cover the Quick Format and Full verification defaults, changes to pending confirmations, and keeping the format fixed while changing the final readback for one target.

**Hardware testing**

- **2.6.0** completed standalone Quick Format and exFAT verification on one physical card. That version ejected the card at the end.
- **2.6.1 development build** encountered error `-69673` during standalone exFAT verification. A separate file-based installation passed SHA-256 verification and ejected successfully.
- **2.7.0 (build 32)** verified exFAT, mounted the card and reselected it after one standalone Quick Format on a Mac with an integrated SD reader. A subsequent installation passed SHA-256 verification for all 27,541 files and the card was ejected. This does not rule out error `-69673` on other attempts. Backup, restore, two-reader cloning and DE10-Nano boot still need hardware validation.
- **Builds 33 and 34** include automatic read checks. Simulated tests cover card removal, reinsertion, permission prompts deferred to preparation, incomplete reads and swaps. The complete write flow with deferred authorization still needs a hardware test.
- **2.8.0 (build 35)** completed a physical copy of 27,541 files and ejected the card after final verification was switched off during copying. The destination data was not verified. Stopping a readback already in progress has been tested in simulation.
- **Build 36** adds manual ejection. Simulated tests cover a busy reader, a swapped card, operating system errors and a click during discovery. In a test with a 31.3 GB SD card in a Mac’s built-in reader, Studio confirmed **Ejected · safe to remove** after two seconds. The next scan no longer listed the card. Ejection does not verify the card’s contents.

### Run the tests and build locally

```sh
/usr/bin/python3 -B -m unittest discover -s Tests
xcrun swiftc -parse-as-library Language.swift EngineText.swift ViewsText.swift HistoryText.swift Card.swift Master.swift History.swift Seal.swift Model.swift Fusion.swift Tests/ModelChecks.swift -o .model-check && ./.model-check
xcrun swiftc -parse-as-library Language.swift EngineText.swift ViewsText.swift HistoryText.swift Card.swift History.swift Tests/HistoryChecks.swift -o .history-check && ./.history-check
/bin/sh Tests/check-bridge.sh
xcodebuild -project MiSTerSD.xcodeproj -scheme MiSTerSD -configuration Release -destination 'platform=macOS,arch=arm64' -derivedDataPath .build build
```

## References

- [Official Mr. Fusion v2.10 release](https://github.com/MiSTer-devel/mr-fusion/releases/tag/v2.10)
- [MiSTer installation guide](https://mister-devel.github.io/MkDocs_MiSTer/setup/software/)
- [First update with Downloader](https://mister-devel.github.io/MkDocs_MiSTer/setup/updater/)
- [macOS storage privacy](https://support.apple.com/guide/security/secddd1d86a6/web)
- [Apple on file system permissions](https://developer.apple.com/forums/thread/678819)
