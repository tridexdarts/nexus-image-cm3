# nexus-image-cm3

Builds a DietPi image for the **Radxa CM3 IO board**.

The base is the official DietPi image for the Radxa ZERO 3, which has the same SoC (RK3566). Its Armbian kernel and bootloader are replaced with Radxa's own packages (the Radxa BSP):

| Package | Purpose |
|---|---|
| `linux-image-radxa-cm3-io` | Radxa kernel (`linux-image-*-rk2410-nocsf`) with the DTB `rk3566-radxa-cm3-io.dtb`, plus `radxa-overlays-dkms` |
| `linux-headers-radxa-cm3-io` | Kernel headers, needed for the DKMS overlays |
| `u-boot-radxa-cm3-io` | Bootloader, written to the boot area of the image (sectors 64 and 16384) |
| `radxa-firmware` | Wi-Fi and Bluetooth firmware |
| `radxa-archive-keyring` | Signing key of the Radxa repository |

apt pinning allows **only these packages** from the Radxa repositories. Everything else comes from Debian or DietPi. The rule lives in `/etc/apt/preferences.d/nexus-radxa`.

## Result

- **Tridex Nexus software** from `https://tridexdarts.github.io/nexus-apt/`: the `nexus` package with Wi-Fi setup through a captive portal (comitup, hotspot `Nexus-<nnn>`), a web panel (port 8080) and a web terminal (port 7681). New releases are installed automatically: `nexus-auto-upgrade.timer` starts `unattended-upgrade` ten minutes after every boot and then once an hour, restricted to the Nexus repository (`/etc/apt/apt.conf.d/52nexus-unattended-upgrades`). Configurable in `config.env` (`NEXUS_PACKAGES`).
- Hostname `nexus`, user `tridex`, member of the hardware groups.
- **No login is possible until the first password is set.** In the image `tridex` has no password, no SSH keys and no passwordless `sudo`, and `root` is locked. The first password will be set by a captive portal later. Because the image contains no secrets, the repository and its releases are public.
- `root` is locked: no login over SSH or on the console. SSH only allows `tridex`.
- OpenSSH instead of Dropbear.
- The **DietPi first-run setup happens during the build.** Updates, DietPi settings, OpenSSH and `Automation_Custom_Script.sh` run in a booted container (`systemd-nspawn --boot`). Afterwards the build checks that `dietpi` is deleted and `root` is locked.
- Ethernet (`eth0`) is brought up by NetworkManager with DHCP; the image has no ifupdown entry for it.
- A device tree overlay (`/boot/dtbo/nexus-pins.dtbo`) disables I2C bus 2, because its two pins (GPIO4_B4, GPIO4_B5) are the Wi-Fi LED and the Wi-Fi reset button of the Nexus software. The RTC of the CM3 IO board sits on that bus and is therefore not used; the time comes from the network.
- **On first boot on the board**, only the following happens, **without internet access**:
  - The root partition and filesystem grow to the full size of the SD card or eMMC (`dietpi-fs_partition_resize`).
  - New SSH host keys and a new `machine-id` are generated (`nexus-firstboot.service`).

## Building the image

### With GitHub Actions (recommended)

- **Build only:** Under *Actions → "Build image" → Run workflow*, leave the field empty. Both images (`nexus-image`, `nexus-installer-image`) are attached to the run as artifacts.
- **Publish a release:** Enter a tag such as `v1.0` in the same dialog, or push a tag:
  ```bash
  git tag v1.0 && git push origin v1.0
  ```

The workflow runs on a native arm64 runner (`ubuntu-24.04-arm`, free for public repositories), so no qemu emulation is needed. On an x86 runner the build still works with qemu, but takes much longer because the first-run setup is emulated (the action's time limit is 6 hours). The logs of the first-run setup are attached to the run as the `build-logs` artifact.

### Locally

```bash
sudo apt install qemu-user-static binfmt-support systemd-container curl xz-utils fdisk e2fsprogs
sudo ./build.sh
# Output: out/nexus.img.xz, out/nexus-installer.img.xz, and a .sha256 for each
```

## Flashing the latest release

```bash
gh release download --repo tridexdarts/nexus-image-cm3 --pattern 'nexus.img.xz*'
sha256sum -c nexus.img.xz.sha256
xz -dc nexus.img.xz | sudo dd of=/dev/sdX bs=4M status=progress conv=fsync
```

`/dev/sdX` is the SD card; check its name with `lsblk` first. balenaEtcher or Raspberry Pi Imager work as well.

## Installing to the eMMC

Every build also produces `nexus-installer.img.xz`: an SD card image that writes the Nexus image to the board's eMMC by itself. Nobody has to log in, and the image needs no user that could run `dd`.

```bash
gh release download --repo tridexdarts/nexus-image-cm3 --pattern 'nexus-installer.img.xz*'
sha256sum -c nexus-installer.img.xz.sha256
xz -dc nexus-installer.img.xz | sudo dd of=/dev/sdX bs=4M status=progress conv=fsync
```

1. Put the card into the board and power it on. The board boots from the SD card even if the eMMC already holds a system.
2. The Wi-Fi LED blinks fast while the eMMC is written and checked (a few minutes). **Everything on the eMMC is erased**, without a question.
3. The board switches itself off. Remove the SD card and power the board on again: it starts from the eMMC like a freshly flashed SD card (first boot, hotspot, portal).

If the Wi-Fi LED stays on instead, the installation failed and the board stays on. The reason is on the HDMI and serial console and in `/var/lib/nexus-installer/last.log` on the SD card.

The card can be used for any number of boards. It always installs when it is booted, so do not leave it in a board. The installer boots into its own systemd target (`systemd.unit=nexus-installer.target`): no network, no hotspot, no login. Its payload is exactly the `nexus.img.xz` of the same build, checked by SHA-256 before writing and read back afterwards. The eMMC is `/dev/mmcblk0`, the SD card `/dev/mmcblk1`; the installer finds the eMMC by its type, not by its name.

Set `BUILD_INSTALLER=0` to skip building it.

## Testing unreleased packages

`NEXUS_LOCAL_DEBS=/path/to/debs sudo -E ./build.sh` installs the `.deb` files from that directory in place of the released Nexus packages, for example the `debs` artifact of a CI run in the nexus repository. Such an image is for testing only: its packages carry a snapshot version and are replaced by the next release through the automatic updates.

## Customizing

All settings are in [`config.env`](config.env).

- **Newer DietPi version:** `DIETPI_IMAGE` stays the same, because DietPi updates the image under the same name. A new build picks up the current version automatically.
- **Newer Radxa kernel:** The meta packages always pull the latest kernel from the Radxa repository. On a running board it arrives through `apt upgrade`.

## Layout

| File | Contents |
|---|---|
| `build.sh` | Download, checksums, partitions, chroot, first-run container, bootloader, shrinking, compression, installer image |
| `files/chroot-setup.sh` | Runs in the aarch64 chroot: Radxa BSP, Armbian removal, `extlinux.conf`, SSH, Nexus packages, user, hostname |
| `files/nexus-uncompress-kernel` | Kernel hook: decompresses `/boot/vmlinuz-*`, because Radxa's U-Boot cannot boot a gzip-compressed kernel |
| `files/nexus-pins.dts` | Device tree overlay: GPIO4_B4/B5 for the Wi-Fi LED and button instead of I2C bus 2 |
| `files/boot/` | Boot speed: early Ethernet link negotiation, comitup waits for wlan0 only |
| `files/installer/` | eMMC installer: script, LED helper and systemd units of `nexus-installer.img.xz` |
| `files/nexus-firstboot*` | First-boot service: SSH host keys and `machine-id` |
| `files/nexus-auto-upgrade.*`, `files/52nexus-unattended-upgrades` | Automatic updates of the Nexus packages (hourly and after boot) |
| `files/nexus-build-firstrun.service`, `files/nexus-build-ping` | Build only: run the DietPi first-run setup non-interactively inside the container; replace `ping`, which GitHub runners block |
| `files/Automation_Custom_Script.sh` | Final step of the DietPi first-run setup: delete `dietpi`, lock `root` |
| `.github/workflows/build.yml` | Build, upload artifacts, publish releases |
