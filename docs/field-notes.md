# Field notes from the original installation

We tested one Petlibro Granary PLAF203 and one UniFi Cloud Gateway Max. The gateway ran both Protect and the translator. A separate computer built the software. It didn't carry the video stream.

| Component | Tested configuration |
| --- | --- |
| Feeder | PLAF203, hardware 1.0.7, software 3.1.59 |
| Gateway | UCG-Max, ARM64, UniFi OS 6.0.19 build 36569 |
| Applications | Core 6.0.132, Network 11.1.61, Protect 7.4.118 |
| Host | Linux 5.4.213-ui-ipq5322, systemd 257 |
| Network | One IPv4 /24 LAN on br0 with the gateway at .1 |
| Media | H.264 HD video, no audio, JPEG previews |

## What worked

The first attempt pointed Protect at the gateway's loopback interface. Protect displayed a password error, but its log reported a restricted URL host. Changing credentials wouldn't have fixed that.

We created a virtual Ethernet pair and put the camera end in a network namespace. The camera obtained a LAN address over DHCP and advertised its own ONVIF endpoint. Protect discovered and adopted it. We left Protect's own configuration files, host routing and firewall rules alone.

We checked three changing frames before and after a service restart. The preview returned a JPEG. Protect showed 1920 × 1080 live video. We selected a recording about 40 seconds in the past and watched playback advance for more than 10 seconds. A lease renewal kept the same address.

Over roughly six minutes the translator service used about 6% of one CPU core on average. Total gateway CPU reached 37–54% in samples taken during live checks. Workloads differed between samples, so we couldn't attribute all the extra load to the translator. The service limits exclude Protect's own recording workload.

The original preview decoder was a static ARM EABI [FFmpeg 7.0.2 build](https://johnvansickle.com/ffmpeg/) on a kernel with 32-bit compatibility. Its binary SHA-256 was `af32cb1e9699107106c3abf5c38cb32c4fb5c1d4b9ed1ab570071b1fcf16dff2`. This identifies the earlier build. Choose a maintained decoder for your own hardware.

## What changed for publication

The trial used the first four patches and an earlier supervisor. The public version adds a fifth patch, a dedicated account, a narrower set of modules and stricter handling of camera identity, network peers, stream requests and decoder input. Keep the scripts, template and binary from the same revision together.

The [motion build](motion.md) passed [offline checks](../SECURITY.md) and a Cloud Gateway Max trial with live video, recorded playback and a motion event in the Protect event feed. Full console reboot, firmware upgrades, DHCP address changes, other models and long-term recording remain unverified.
