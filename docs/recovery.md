# Recover a stalled feeder stream on a Cloud Gateway Max

Use this optional monitor only with **continuous recording**, the [gateway launcher](../gateway/start), the [motion build](motion.md) and interleaved RTSP over TCP. It expects one dedicated virtual camera. Leave it off on a standby console, a CloudKey or an installation that records only on demand.

## What it checks

In one outage, Protect showed the camera as connected after a reconnect. The translator stayed alive and answered keepalives. Its decoded sample count stopped advancing, and the recorder received only a few dozen bytes between checks. Restarting the feeder service restored the video without restarting Protect.

The monitor samples the recorder's TCP receive counters and the translator's decoded sample count every 15 seconds. The counter advances on a still scene too. No pictures, camera keys or playback URLs pass through the monitor.

- After about 60 seconds without a sustained stream, the monitor asks systemd to restart only an active `feeder-video.service`. A socket must receive at least 4 KiB between checks to count as video traffic.
- While Protect subscribes, a frozen sample counter also triggers recovery after about 90 seconds, even if traffic continues. Without a sample count, the monitor can check traffic only.
- It waits at least three minutes between attempts and permits at most two attempts in 30 minutes. The history in `/run/feeder-recovery` survives monitor restarts and clears on reboot.
- A restart interrupts this camera's recording. Reconnection takes additional time. Check playback after any incident. These checks cannot prove that Protect saved footage or detect every repeated image.

## Install

1. Verify the camera already records, and keep the original service's startup conditions and binary integrity checks. The monitor requires Linux, Python 3.10 or later, systemd, iproute2 with `ss -ntHiO`, and the gateway layout in the [installation guide](install.md).
2. On the build machine, run `bash gateway/test.sh`. Copy the reviewed files `gateway/recovery.py` and `gateway/feeder-recovery.service` to a private staging directory on the gateway. Compare checksums before installing. The monitor executes as root to request a service restart. Only root should be able to modify those files and their parent directories.
3. In the staging directory, run the following checks as root. The empty lock coordinates with any local security updater. The monitor respects the disabled state and the `security-block` file. Keep both checks in the service itself too.

```bash
set -eu
d=/data/feeder-video
test "$(stat -c '%u:%a' "$d")" = 0:750
test ! -e "$d/recovery.py"
test ! -e /etc/systemd/system/feeder-recovery.service
if [ ! -e "$d/security.lock" ]; then
  (umask 077; set -C; : > "$d/security.lock")
fi
python3 -I -B recovery.py --check
```

Continue only if the probe prints `warming` and then `healthy`. The probe never requests a restart.

```bash
install -o root -g root -m 600 recovery.py /data/feeder-video/recovery.py
install -o root -g root -m 644 feeder-recovery.service /etc/systemd/system/feeder-recovery.service
systemctl daemon-reload
systemctl enable --now feeder-recovery.service
sleep 22
systemctl is-active feeder-recovery.service feeder-video.service
journalctl -u feeder-recovery.service -n 10 --no-pager
```

Check for `healthy`, then confirm live video and recorded playback. Restore the console's previous SSH setting. If you see `cooldown`, inspect camera power, connectivity, Protect and the security logs. Leave security blocks in place.

## Stop monitoring

Run `systemctl disable --now feeder-recovery.service` before switching to on-demand recording or removing the feeder. This command leaves the video service and other cameras alone. Check both systemd units after firmware updates.
