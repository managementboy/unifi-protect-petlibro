# Security and review results

Use this project only on a trusted LAN where you control the gateway and the devices on the segment. Never expose the camera ports to the internet. UniFi Protect can store private video. Check who can view and export recordings, and set a retention policy.

## Trust boundaries

- **Gateway.** The supervisor and BusyBox DHCP client run as root. The service adds a virtual Ethernet pair to the LAN bridge. The namespace has no configured default route, but it can reach the local subnet. It provides network separation only. It doesn't sandbox the filesystem or authenticate the camera.
- **Recorder.** The HTTP, RTSP and discovery handlers check the source IPv4 address. They accept the configured gateway address only. This trusts every process that can use that address. IP and MAC checks don't prevent impersonation. The camera endpoints use plaintext and have no login check. Treat adoption form values as public.
- **Camera.** Treat the 20-character UID as a secret. The supervisor opens a root-only file for the worker. The worker disables process dumps and builds the source URL in memory. The UID stays sensitive even when it doesn't appear on a command line. Root and the translator remain trusted.
- **Decoder.** FFmpeg receives H.264 over a pipe and a minimal environment. It shares the worker's account and namespace. Use a maintained build. Limits on snapshot size and concurrency don't bound every upstream allocation.
- **Recovery.** The service checks DHCP and the neighbor table. A cached MAC can outlive a disconnected camera. A forced shutdown can leave stale interfaces. Follow the [recovery steps](docs/install.md#stop-and-roll-back) before restarting.

## CloudKey extension

The [CloudKey launcher](docs/cloudkey.md) uses a dedicated point-to-point link and a routed camera. The only configured application peer is the CloudKey end of that link. The launcher checks IPv4 input, blocks forwarding and applies default-deny rules inside its network namespace before the interfaces come up. DHCP still runs as root with a reduced capability set. No source-IP check can authenticate the physical feeder across a router. Confirm the DHCP reservation and hardware identity before activation.

Claude and Antigravity reviewed the initial CloudKey launcher. Their feedback led to changes in the public namespace and DHCP controls. The address parser and generated rule arguments passed offline checks. The review did not validate the final firewall on the target kernel. A forced kill may leave stale interfaces. Use the documented recovery procedure and avoid deleting interfaces based only on their names.

## Original gateway prepublication review

This was a bounded source and offline release review. Claude and Antigravity reviewed sanitized candidate code in two rounds. Their feedback informed changes to the service account, camera UID handoff, decoder limits and protocol handlers. They didn't certify the final revision. No live camera, controller or recorder was part of this audit.

| Review area | Changes and checks |
| --- | --- |
| Access | Limited modules, registered routes and source IP. Removed remote restart, RTSP publishing and the audio backchannel. Tested the peer filter, discovery and ONVIF profile validation. |
| Local privileges | Added file owner and mode checks, a dedicated worker, capability drops and a root-opened UID file. Stripped the decoder environment and restricted its input format and protocols. |
| Snapshot handling | Fixed a decoder output path that could skip the size limit. Added tests for oversized input and output, environment isolation and timeouts. |
| Network and recovery | Disabled IPv6 on the virtual LAN interface, bounded DHCP inputs and documented manual recovery. Ran shell syntax, ShellCheck and lease tests. |
| Publication | Used a fresh Git history, reviewed the file list and MIT notices, and checked staged content for private identifiers, addresses, credentials and binary material. |

For the previous pin (`731865bb`), two clean offline Linux ARM64 builds with Go 1.24.12 produced the same SHA-256, `ce9f39446101cab89b31de65bf0a1012674a202c9834f5494375cf05cbe110cc`. Toolchain changes can change that hash. Use a supported Go release for your build.

The update to `v1.9.15-petlibro.1` passed the launcher checks and four Go package tests. An isolated Linux ARM64 cross-build with Go 1.27.5 produced SHA-256 `0e47a7d302f60638fba620c98dbf92e5ca6e3c6535d631aa6a0ba94817d50347`. This is a build result only.

Before that update, in an isolated network with a dummy identifier, a native build answered ONVIF profile and stream URI requests and RTSP OPTIONS. General configuration and stream-list requests returned 404. A snapshot with a source override returned 400. A separate FFmpeg check converted synthetic H.264 to a 640 × 360 JPEG.

This review covered the integration source. It excluded a full audit of upstream dependencies, FFmpeg, firmware and Protect. The motion build subsequently ran with a physical feeder and an existing Protect camera on a Cloud Gateway Max. Fresh adoption with this build, gateway reboot and firmware upgrade remain unverified. See [field results for the earlier prototype](docs/field-notes.md).

## Motion build

The sixth patch uses the existing peer restrictions. It adds no listening port or outbound callback. PullPoint subscriptions expire after five minutes without renewal. The service limits concurrent subscriptions to eight. A camera frame over 2 MiB never enters the motion sampler. The preview and motion workers share one decoder slot.

The Linux ARM64 build with Go 1.27.5 produced SHA-256 `007a7be689a82e03685b0beacc95bd62e27e7e25b3804721c11c7afb3044a69a`. The targeted tests, detector race check and binary vulnerability scan passed at build time. The scan covers known Go vulnerabilities. Keep checking FFmpeg separately. See [motion verification](docs/motion.md).

## Report a security concern

Use **Security → Report a vulnerability** on GitHub if available. Otherwise, open a public issue asking for a private contact channel without including details. Don't post video, camera identifiers, stream URLs, credentials, raw logs or console backups.

## Optional continuous-recording monitor

The [recovery monitor](docs/recovery.md) runs as root so it can request a restart of the fixed feeder service. The unit removes Linux capabilities, hides the camera identity file and mounts the system read-only except for its runtime state and private temporary files. It still has access to systemd. Protect the script, unit and their parent directories against modification by other users.

The monitor reads kernel socket counters and a numerical status response on the virtual camera's existing ONVIF endpoint. It never uses the camera UID, recorder API key or playback link. These measurements are local availability signals. A compromised device could falsify them. Use this only in the trusted network described above.

The automated tests use simulated failures. The live gateway passed the read-only probe and ran the restricted unit with healthy traffic. We verified recovery by restarting the stalled feeder manually before enabling the monitor. We have not forced a second outage or rebooted the console.
