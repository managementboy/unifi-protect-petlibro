# Petlibro camera for UniFi Protect

Record video from a Petlibro Granary PLAF203 feeder in UniFi Protect using a UniFi console. The console runs a small translator alongside Protect. You need a Linux machine for the build. You can turn it off after installation.

**Experimental and unsupported.** The Cloud Gateway Max recorded 1080p video and reported [motion events](docs/motion.md) in Protect. The CloudKey has passed standby checks only. Read [the field notes](docs/field-notes.md) before deciding whether to try it.

## Choose your console

| Console | Network layout | Verification |
| --- | --- | --- |
| [Cloud Gateway Max](docs/install.md) | Gateway and Protect on the same console, feeder on the LAN | 1080p recording, playback and motion events verified. |
| [CloudKey Gen2 Plus](docs/cloudkey.md) | Separate router, feeder on a routed IoT subnet | A site-specific standby test passed. Live adoption and recording remain unverified. |

Use the guide for your console. The launchers use different interfaces, addressing and local files. The diagram and steps below describe the Cloud Gateway Max.

## How it works

The feeder supplies H.264 over its own LAN protocol. Protect expects an ONVIF camera. The translator gives Protect a camera to discover and a video stream to record.

```text
PLAF203 on Wi-Fi
   |  local video over UDP 32761
   v
Cloud Gateway Max
   |-- virtual camera with its own DHCP lease
   |     |-- WS-Discovery     UDP 3702
   |     |-- ONVIF and JPEG   TCP 1984
   |     '-- RTSP video       TCP 8554
   '-- UniFi Protect stores and plays the recordings
```

The service uses a Linux network namespace to give the virtual camera a separate network interface on the same LAN. Protect rejected a loopback address in the original trial. A distinct LAN device worked with [Protect's third-party camera workflow](https://help.ui.com/hc/en-us/articles/26301104828439-Third-Party-Cameras-in-UniFi-Protect).

The live stream keeps its original H.264 video. FFmpeg decodes still frames for previews and [motion detection](docs/motion.md). This project doesn't control meals, capture audio or require a Petlibro cloud password. It doesn't change Protect, the feeder firmware or the host firewall.

## Before you start

- Use a gateway you administer and can recover locally. Custom software on a router can interrupt the network and affect warranty coverage. Review [Ubiquiti's console guidance](https://help.ui.com/hc/en-us/articles/204909374-Connecting-to-UniFi-with-Debug-Tools-SSH).
- Use a **trusted LAN**. The translator checks the gateway's source IP. The camera endpoints have no password authentication or TLS. Any untrusted device on that segment makes this setup unsuitable.
- Check for an ARM64 UCG-Max, Protect storage, `br0`, a /24 IPv4 LAN, a gateway ending in `.1`, DHCP and a provisioned PLAF203. You need your camera's **20-character UID**. Confirm that you have it before changing the router.
- Other consoles, firmware versions, feeder models and VLAN layouts need their own tests. The installer steps assume Linux administration experience.

## Set up the camera

1. [Check compatibility and build the translator](docs/install.md#1-check-the-equipment).
2. [Install the service and configure your own device](docs/install.md#3-stage-the-files).
3. [Run a timed trial and adopt the camera](docs/install.md#5-run-a-timed-trial).
4. [Verify playback and check startup](docs/install.md#6-verify-recordings-and-enable-startup).
5. [Check motion in Protect](docs/motion.md) and [avoid duplicate alerts](docs/motion.md#count-each-movement-once).

For continuous recording on the Cloud Gateway Max, you can [monitor the stream and restart a stalled translator](docs/recovery.md).

Read [Security and review results](SECURITY.md) for what the checks cover, what remains untested and how to report a problem privately.

See [Review upstream updates](docs/updates.md) for daily dependency checks, candidate builds and the console update procedure.

## Acknowledgements

Thank you to Tanner Lane and the [Petlibro Local](https://github.com/tannerln7/Petlibro-Home-Assistant) contributors. Their work on [Petlibro support for go2rtc](https://github.com/tannerln7/go2rtc) lets the translator read video directly from the PLAF203 over the local network.

[Alexey Khit's go2rtc](https://github.com/AlexxIT/go2rtc) provides the RTSP server and ONVIF support. Our original build used [mkaand's fork](https://github.com/mkaand/go2rtc/tree/731865bb192c0d166db190929d732f8a63a98ea8). We now build from [Tanner Lane's release](https://github.com/tannerln7/go2rtc/tree/a1fd31fd43d26ec195339db032d8251e40222b04). [FFmpeg](https://ffmpeg.org/) creates JPEG previews for Protect.

## Source and license

This project distributes source under the [MIT license](LICENSE). The [build script](build.sh) applies six patches to a pinned revision of the fork. The fifth limits camera access to read-only video. The sixth adds motion events. See the [third-party notices](THIRD_PARTY_NOTICES) for both upstream MIT licenses. Go dependencies and any FFmpeg build you obtain retain their own licenses.

This community project has no affiliation with Petlibro, TUTK or Ubiquiti.
