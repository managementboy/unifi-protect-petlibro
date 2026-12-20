# Show feeder motion in UniFi Protect

The translator detects image changes and sends ONVIF PullPoint events to Protect. A person, a pet or a moving shadow can trigger it. It cannot tell which pet visited or confirm that food came out.

## Install and verify

1. Follow the [Cloud Gateway Max guide](install.md) or [CloudKey guide](cloudkey.md). Build from the pinned source with all six patches. Use the existing camera identity when upgrading. If you have an integrity monitor, update its trusted manifest with the reviewed binary using its normal change procedure.
2. Keep continuous recording on during verification. Check live video and seek back into a new recording. Leave audio and unrelated cameras unchanged.
3. Check that Protect shows motion detection for this camera. If an existing camera still appears as video-only, wait for a reconnect. In our test, Protect cached the old capabilities until we restarted the **Protect application** once. Schedule this step carefully. It interrupts recording on every camera that uses that recorder. Keep the camera and its history.
4. Move a hand through the picture for five seconds. Step out of view for at least ten seconds. Look for an event on this camera in Protect. If you use the [Protect event feed](https://developer.ui.com/protect/v7.4.96/get-v1subscribeevents), match the camera ID and event type `motion`. Multiple updates can refer to the same start time.
5. Check recording continuity and console load again. If playback suffers, restore the previous reviewed binary and its matching manifest. Never roll back to a build with a known security issue.

## Count each movement once

If you send alerts from the Protect event feed, handle both `add` and `update`. In the [Cloud Gateway Max trial](field-notes.md#motion-trial-on-december-20-2026), we saw the first detection in an `update` message.

1. Accept only messages where `item.type` is `motion` and `item.device` matches the feeder camera ID on this recorder.
2. Compare `item.start` with the last start time you accepted for that camera. In our trial, Protect supplied Unix milliseconds. Ignore missing, duplicate and older start times.
3. Save the new start time before sending an alert. If another update changes only the end time, keep it under the same event.

## How detection works

While Protect subscribes, the translator samples H.264 keyframes from the existing stream about once per second. It skips work when the decoder is busy. It keeps a small brightness grid in memory, compensates for uniform exposure changes and looks for clusters of changed cells. A match holds motion active for ten seconds after the last change. The detector saves no pictures and opens no extra session with the feeder.

Small movements and very brief visits can be missed. Test day and night lighting before relying on alerts. We verified a real motion event on a Cloud Gateway Max. The CloudKey standby check did not use a live camera.
