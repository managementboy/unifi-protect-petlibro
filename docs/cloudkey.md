# CloudKey Gen2 Plus with a separate router

Use this variant if Protect runs on a CloudKey Gen2 Plus with a single Ethernet interface and the feeder lives on a separate, routed IoT subnet. The CloudKey keeps its existing LAN address. The translator uses two interfaces in a Linux network namespace.

- A private virtual Ethernet pair connects Protect to the translator. Protect connects to the second usable address of an unused /30. Only the first usable address passes the translator's source-IP check.
- A macvlan interface obtains a DHCP lease on the CloudKey's LAN. Live mode adds a single host route through your router to the feeder. The namespace has no default route. The DHCP address is **not the adoption address**.

The installation adds a temporary connected route on the CloudKey. The public launcher applies a default-deny IPv4 firewall inside the disposable namespace. It leaves the host and router firewalls unchanged. It permits DHCP, discovery, ONVIF and RTSP over TCP. Live mode also permits outbound UDP to the camera and associated replies. Use interleaved RTSP over TCP. Separate UDP media ports are blocked. Use a trusted LAN and read [Security](../SECURITY.md) first.

## What we verified

An installed version with fixed addresses passed a standby check on an ARM64 UCK G2 Plus with UniFi OS 6.1.7 and Protect 7.4.118. The CloudKey obtained a DHCP lease and answered ONVIF GetProfiles and RTSP OPTIONS. The general streams API returned 404. The link and namespace disappeared after the check. Protect remained active.

The public launcher adds a local address file, namespace firewall rules and a narrower capability set for the DHCP client. We tested address parsing and rule generation offline. The fixed-address trial predates these changes. We haven't verified kernel enforcement of the rules, DHCP with reduced capabilities or hardware compatibility of this variant. **Real feeder video, Protect adoption, recording, reboot and firmware upgrades remain unverified on this model.** The standby check doesn't use the physical feeder or show a camera in Protect.

## Prepare the console

1. Confirm you have local recovery access, a current backup and an authorized maintenance window. This unsupported customization can interrupt recording. Review [Ubiquiti's SSH guidance](https://help.ui.com/hc/en-us/articles/204909374-Connecting-to-UniFi-with-Debug-Tools-SSH). Restore your original access settings afterward.
2. Check for an ARM64 CloudKey with `eth0` on a /24, Linux network namespaces, veth, macvlan, iptables with connection tracking in network namespaces, systemd, Bash, BusyBox udhcpc, iproute2, setpriv, flock, sysctl, curl, timeout and GNU utilities. The switch port must allow a second MAC address. Check that `fcprotect`, `fcampilot`, `feeder-video` and the installation directory are unused.
3. Reserve the CloudKey and feeder addresses. Confirm that your router permits the translator's DHCP client to reach the camera over UDP 32761. Don't expose the camera to the internet. Use private IPv4 addresses with distinct /24 prefixes for the LAN, camera and virtual link. Choose a /30 that doesn't overlap any local, VPN or static route.
4. Follow [the workstation build steps](install.md#2-build-on-a-linux-workstation). Also run `./cloudkey/test.sh`. Stage the resulting translator, a trusted compatible FFmpeg, and the `gateway` and `cloudkey` directories in a root-only directory. Compare file hashes before installing.

## Install in standby

Use [the file installation steps](install.md#3-stage-the-files) with one substitution. Replace the line installing `gateway/start` and `gateway/dhcp` with the following command.

```bash
install -o root -g root -m 0700 cloudkey/start gateway/dhcp "$dest/"
```

Skip the gateway identity and startup steps. Use the CloudKey instructions below instead. Leave the service disabled and the `enabled` marker absent.

In a root Bash session, set the four addresses on one line. The order is CloudKey, LAN router, physical camera and CloudKey end of the private link. Replace all example values. The last octet of the fourth address must be 1, 5, 9 or another number one greater than a multiple of four. The translator takes the next address. The example gives it `10.90.10.2`.

```bash
cd /data/feeder-video
umask 077
printf '%s\n' '10.20.30.5 10.20.30.1 10.40.50.9 10.90.10.1' > addresses
{ printf fe; od -An -N5 -tx1 /dev/urandom | xargs printf ':%s'; printf '\n'; } > uplink-mac
cat /proc/sys/kernel/random/uuid > wsd-id
chown root:root addresses uplink-mac wsd-id
chmod 0600 addresses uplink-mac wsd-id
systemctl daemon-reload
```

Generate the MAC and UUID only on first installation. Check that the generated MAC is unused. Preserve both across updates. The uplink needs an available DHCP lease of at least two minutes. If a namespace filter or DHCP check fails, stop and check console compatibility. Don't remove protections to force the trial to start.

Run this time-limited test under systemd. It creates temporary network interfaces and uses a dummy camera identifier. It doesn't need `camera.env` or request a video frame.

```bash
systemd-run --quiet --wait --collect --pipe --unit=feeder-video-check \
  -p RuntimeMaxSec=45 -p TimeoutStopSec=15 -p CPUQuota=55% \
  -p MemoryLimit=152M -p TasksMax=50 -p NoNewPrivileges=yes \
  -p LimitCORE=0 /data/feeder-video/start --check
ip netns list
ip link show
systemctl show feeder-video -p ActiveState -p UnitFileState
```

Expect a pass message, no remaining `fcampilot` or `fcprotect`, and an inactive, disabled service. Stop here until the camera is present.

## Try real video

1. Verify the feeder by its physical MAC address and DHCP reservation. The launcher can't check a routed camera's MAC. Stop any previous translator using the same camera. Use only the hidden UID entry block in [the identity instructions](install.md#4-set-the-camera-identity) to create the root-only `camera.env`.
2. Follow the [timed trial](install.md#5-run-a-timed-trial) through service startup. Inspect `ip netns exec fcampilot ip route`. Expect the private link, a connected LAN and one route to the camera. Stop on any unexpected route.
3. In Protect, try the [third-party camera workflow](https://help.ui.com/hc/en-us/articles/26301104828439-Third-Party-Cameras-in-UniFi-Protect). If discovery doesn't list the camera, try advanced adoption at the translator's private address on port 1984. Use only disposable form values. If Protect rejects this address, stop the trial. Keep existing cameras and recordings.
4. Verify live video and recorded playback. Check [motion events](motion.md) separately, then follow [the startup checks](install.md#6-verify-recordings-and-enable-startup). Enable startup only after verifying that the service reconnects to the same camera.

## Roll back

Run `systemctl disable --now feeder-video`, remove only the service's `enabled` marker and stop any pending trial timer. Verify the private interface and namespace disappeared. A forced kill can leave them behind. The launcher refuses to reuse unknown interfaces. With the unit stopped, check `ip netns pids fcampilot`, both ends of the veth pair and the saved uplink MAC against `fcuplink` in the namespace. Only after confirming ownership and an empty namespace, remove the leftover pair with `ip link del fcprotect` and the namespace with `ip netns del fcampilot`. Leave `eth0` alone.
