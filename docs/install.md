# Install on a Cloud Gateway Max

These steps cover a first installation. Stop if your network differs from the assumptions below. Don't overwrite an existing installation or copy another camera's identity.

## 1. Check the equipment

1. Set up your own feeder on Wi-Fi in the Petlibro app. Verify live video, then close the viewer. Identify its IPv4 address and MAC address in UniFi Network. Reserve that address. The feeder must be reachable over UDP 32761 from the same LAN.
2. Locate the exact 20-character camera UID in your own device records or an existing authorized Petlibro camera configuration. For an existing go2rtc source, it's the value of `uid` before the next `&`. Keep it private. The account ID, password and MAC won't work. If the UID is unavailable, ask Petlibro whether it can supply the camera identifier for your model. This project has no UID lookup or verified in-app retrieval procedure.
3. Check Protect storage and free space. Save a current console backup and arrange local recovery access. Schedule a maintenance window. Use a protected administrator terminal with no session recording when handling the UID.
4. Verify the following on the console using Bash as the authorized administrator. These checks only read state.

```bash
uname -m
systemctl --version
ip -o -4 addr show br0
cat /sys/class/net/br0/address
ip netns list
ip link show
busybox --list | grep -x udhcpc
command -v bash flock setpriv sysctl ping install od useradd systemd-run
setpriv --help
df -h /data
free -m
```

Check for ARM64 (`aarch64`), a single LAN such as `192.0.2.1/24`, a trusted DHCP server with leases of at least two minutes and no guest access. The example uses documentation addresses. Substitute your actual values throughout. Verify network namespace and veth support, executable storage under `/data`, standard Linux utilities, systemd resource controls and the capability options in [start](../gateway/start). The kernel needs IPv4 multicast. Don't install packages on the gateway to force compatibility.

The names `fcampilot`, `camtest0`, `feeder-video` (user, group and unit), `feeder-video-trial-stop` and `/data/feeder-video` must be free. Check with `getent`, `systemctl list-unit-files` and the network commands above. Stop if an object already exists.

## 2. Build on a Linux workstation

Use an unprivileged user, Bash, Git, tar, GNU core utilities and a supported Go release compatible with Go 1.26 or newer. The test runner needs local UDP loopback, executable temporary space and Linux `/proc`. Review the scripts before running them.

```bash
git clone https://github.com/managementboy/unifi-protect-petlibro.git
git clone https://github.com/tannerln7/go2rtc.git
cd unifi-protect-petlibro
git rev-parse HEAD
go version
./gateway/test.sh
./cloudkey/test.sh
./build.sh ../go2rtc ../translator
sha256sum ../translator
```

The build reads Git object `a1fd31fd43d26ec195339db032d8251e40222b04`, applies six patches in a temporary directory, tests five packages and cross-compiles for Linux ARM64. It refuses to overwrite an existing output. Keep the Go checksum database enabled. An initial build needs network access to download Go dependencies. With a populated module cache, set `GOPROXY=off` for an offline build. Use the resulting binary. A standard go2rtc download lacks these restrictions.

Obtain a maintained, trusted Linux ARM64 FFmpeg binary separately. Verify its publisher and integrity before copying it. Use a build that supports the target kernel, pipe input and output, H.264 decoding, scaling and MJPEG encoding. A static binary avoids reliance on missing gateway libraries. [FFmpeg lists download sources](https://ffmpeg.org/download.html). Record the version and SHA-256 of both executables. A matching checksum after upload verifies transfer integrity only.

## 3. Stage the files

Use your existing authenticated administration channel to copy `translator`, `ffmpeg` and the repository's `gateway` directory to a new root-only staging directory. The example uses `/data/feeder-stage`. Keep the camera UID out of staging. Compare file hashes on both machines. Never copy a private project tree or a Git history to the router.

On the gateway, use a root Bash shell. Run one section at a time and stop on any error. Create a dedicated non-login system account and group. Confirm the account has no other users of its numeric UID or group and no supplementary privileges.

```bash
umask 077
cd /data/feeder-stage
sha256sum translator ffmpeg gateway/{start,dhcp,template,feeder-video.service}
useradd --system --user-group --no-create-home --shell /usr/sbin/nologin feeder-video
id feeder-video
dest=/data/feeder-video
install -d -o root -g feeder-video -m 0750 "$dest"
install -o root -g root -m 0755 translator ffmpeg "$dest/"
install -o root -g root -m 0700 gateway/start gateway/dhcp "$dest/"
install -o root -g root -m 0600 gateway/template "$dest/"
install -o root -g root -m 0644 gateway/feeder-video.service /etc/systemd/system/
cd "$dest"
```

The launcher checks the exact modes above. It runs the translator and its decoder under the dedicated account. Only the supervisor and DHCP client need root at runtime.

## 4. Set the camera identity

In the same shell, replace both example addresses and enter the physical feeder's MAC when prompted. Generate the two virtual MACs and discovery UUID **once**. Keep the files for upgrades.

```bash
cd /data/feeder-video
umask 077
printf '%s\n' 192.0.2.1 > gateway-ip
printf '%s\n' 192.0.2.84 > feeder-ip
read -r -p 'Physical feeder MAC (colon separated): ' mac
printf '%s\n' "$mac" > feeder-mac
new_camera_mac() {
  printf 'fe'
  od -An -N5 -tx1 /dev/urandom | awk '{for(i=1;i<=NF;i++) printf ":%s",$i; print ""}'
}
new_camera_mac > host-mac
new_camera_mac > virtual-mac
cat /proc/sys/kernel/random/uuid > wsd-id
cat host-mac virtual-mac /sys/class/net/br0/address
```

Confirm all three addresses are distinct and that both generated MACs are unused. The host MAC must sort above the current bridge MAC in lowercase hexadecimal. A lower address could change the gateway's bridge identity. If the launcher rejects it, stop and check the values. Reserve an unused DHCP address for `virtual-mac` in UniFi Network. This is the virtual camera's address. Keep it separate from the physical feeder and gateway.

Enter the UID with terminal echo and tracing disabled. Don't paste it into a command, issue or screenshot.

```bash
set +x
read -r -s -p 'Camera UID: ' camera_uid
printf '\n'
if [[ $camera_uid =~ ^[A-Za-z0-9_-]{20}$ ]]; then
  printf 'PETLIBRO_UID=%s\n' "$camera_uid" > camera.env
else
  printf '%s\n' 'Invalid UID. Stop here and check the identifier.' >&2
fi
unset camera_uid
```

Check that `camera.env` exists and has mode `0600` without printing its contents. All eight identity and configuration files, including `template`, must belong to `root:root` and have mode `0600`. Keep a secure backup of these files outside Git. Remove the staging copies after verification.

## 5. Run a timed trial

Open a second local administration session for recovery. Check router performance throughout the trial. Arm a stop timer before starting the service. This timer won't survive a reboot or recover a frozen gateway. Leave automatic startup disabled for now.

```bash
cd /data/feeder-video
test -s camera.env && install -o root -g root -m 0600 /dev/null enabled
systemctl daemon-reload
systemd-run --unit=feeder-video-trial-stop --on-active=15m /usr/bin/systemctl stop feeder-video.service
systemctl is-active feeder-video-trial-stop.timer
```

Continue only if the timer is active. Check that `/usr/bin/systemctl` is the correct path on your console.

```bash
systemctl start feeder-video
systemctl show feeder-video -p ActiveState -p NRestarts -p MemoryCurrent
ip netns exec fcampilot ip -4 addr show cam0
ip netns exec fcampilot ip route
ip netns exec fcampilot ip -6 route
cat /sys/class/net/br0/address
```

Allow up to 20 seconds for DHCP. Check the lease against the virtual MAC, verify the bridge MAC stayed unchanged and confirm that the namespace has only its connected IPv4 subnet and no default route. A running supervisor doesn't prove that a stream works.

1. Open a clean browser profile without saved passwords. In Protect settings, enable **Discover Third-Party Cameras**. Open **Devices** and match the new camera to the virtual DHCP address. See [Ubiquiti's adoption guide](https://help.ui.com/hc/en-us/articles/26301104828439-Third-Party-Cameras-in-UniFi-Protect).
2. Select that camera only. If Protect requires a username and password, supply unique, disposable values. This translator ignores them. Never use an existing password. Name the device and select a recording policy that fits your storage.
3. Check that the preview shows the correct feeder. Verify moving video for at least a minute. Don't delete any existing recorder history or repurpose another camera.

## 6. Verify recordings and enable startup

Seek backwards on the timeline into the test interval. Check that the video plays and the image changes, then return to live view. Verify [motion events](motion.md) separately. Restart the service with `systemctl restart feeder-video` and check that Protect reconnects to the same device. Watch latency, CPU, memory, other cameras and network stability. If anything deteriorates, stop the trial.

Let the timer stop the service. Check that `camtest0` and `fcampilot` disappear and that the host's network still works. If every check passes and you want to keep recording, run the following after the timer expires.

```bash
systemctl enable --now feeder-video
systemctl is-enabled feeder-video
systemctl show feeder-video -p ActiveState -p NRestarts -p MemoryCurrent
```

Verify recordings again after DHCP renewal and after your next planned gateway reboot. Upgrades can remove the account, service or files. Recheck permissions, identity, network layout and resource use before restarting after an update.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Restarts every minute | Inspect `journalctl -u feeder-video -n 20` locally. Check file ownership, service account, tool support and the reported startup stage. |
| No DHCP lease | Confirm the virtual MAC reservation, /24 subnet, free addresses, lease length and bridge membership. |
| Identity check fails | Compare the feeder's current MAC and reserved IP. Check client isolation and reachability on the intended trusted LAN. |
| Protect reports incorrect credentials | Match the virtual DHCP address, check discovery and confirm that Protect originates traffic from the configured gateway IP. A loopback URL failed in the original trial. |
| Live video works but previews fail | Verify FFmpeg architecture, supported codecs and permissions. Close competing viewers and check service memory. |
| Stale video with an active service | Verify recorded playback and the physical feeder's Wi-Fi. For continuous recording, use the [optional recovery monitor](recovery.md). Restart the service once and inspect the result. |

Don't disable the peer filter, forward ports or share raw logs to troubleshoot.

## Stop and roll back

```bash
systemctl disable --now feeder-video
systemctl is-active feeder-video
ip netns list
ip link show
```

Expect `inactive`. Remove only the `/data/feeder-video/enabled` marker to prevent manual startup. If you stopped early, also stop the trial timer if still active. Keep Protect's camera record and footage.

A forced kill can leave network objects behind. The launcher refuses to take over existing objects. With the unit stopped, compare `ip -d link show camtest0` and `ip netns exec fcampilot ip -d link show cam0` against your saved host and virtual MACs. Confirm both ends form the same veth pair and that `ip netns pids fcampilot` is empty. Only after verifying ownership, an administrator can remove that pair with `ip link del camtest0` and the empty namespace with `ip netns del fcampilot`. If ownership is uncertain, leave both alone. Never delete the bridge.

For permanent removal, remove the installed unit, run `systemctl daemon-reload` and retire only the dedicated account, files and DHCP reservation you created. Store or dispose of the UID securely. If moving the feeder, stop this service before activating another instance.
