"""Simulate recorder outages without touching a camera or running systemctl."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import recovery as r


class Recovery(unittest.TestCase):
    def setUp(self):
        self.m = r.Monitor()
        self.m.observe('run', {'sock': 718}, 5798, 0)

    def test_idle_control_packets(self):
        for t in (15, 30, 45):
            self.assertEqual(self.m.observe('run', {'sock': 765}, 5798, t), 'waiting')
        self.assertEqual(self.m.observe('run', {'sock': 811}, 5798, 60), 'stalled')

    def test_no_clients_and_socket_churn(self):
        self.assertEqual(self.m.observe('run', {}, 5798, 15), 'waiting')
        self.assertEqual(self.m.observe('run', {'other': 50000}, 5800, 60), 'stalled')

    def test_transient_loss(self):
        self.m.observe('run', {}, 5798, 15)
        self.m.observe('run', {'new': 50}, 5800, 30)
        self.assertEqual(self.m.observe('run', {'new': 55000}, 5810, 45), 'healthy')
        self.assertEqual(self.m.observe('run', {}, 5810, 60), 'waiting')

    def test_frozen_decoder(self):
        for t in (15, 30, 45, 60, 75):
            self.assertEqual(self.m.observe('run', {'sock': t * 1000}, 5798, t), 'video traffic only')
        self.assertEqual(self.m.observe('run', {'sock': 90000}, 5798, 90), 'stalled')

    def test_no_subscribers(self):
        self.assertEqual(self.m.observe('run', {'sock': 90000}, None, 100), 'video traffic only')
        self.assertEqual(self.m.observe('run', {'sock': 110000}, None, 300), 'video traffic only')

    def test_new_invocation(self):
        self.assertEqual(self.m.observe('new', {}, 0, 80), 'warming')
        self.assertEqual(self.m.observe('new', {}, 0, 130), 'waiting')

    def test_limits(self):
        self.m.restarts = [100]
        self.assertEqual(self.m.observe('run', {}, 0, 279), 'cooldown')
        self.assertEqual(self.m.observe('run', {}, 0, 280), 'stalled')
        self.m.restarts.append(280)
        self.assertEqual(self.m.observe('run', {}, 0, 1899), 'cooldown')
        self.assertEqual(self.m.observe('run', {}, 0, 1900), 'stalled')

    def test_socket_filter(self):
        peer = '192.0.2.2'
        line = '0 0 192.0.2.1:4567 192.0.2.2:8554 cubic bytes_received:91358'
        rows = line + '\n' + line.replace('.1:', '.7:')
        self.assertEqual(r.counters(rows, '192.0.2.1', peer), {'192.0.2.1:4567': 91358})
        with self.assertRaises(ValueError):
            r.counters('unknown format', '192.0.2.1', peer)

    def test_safety_and_restart(self):
        with tempfile.TemporaryDirectory() as d, patch.object(r, 'ROOT', Path(d)), \
                patch.object(r, 'HISTORY', Path(d)/'state'), patch.object(r, 'command') as cmd, \
                patch.object(r, 'samples', return_value=5798), patch.object(r.time, 'monotonic') as clock:
            clock.return_value = 10
            self.assertEqual(self.m.check(True), 'inactive')
            (r.ROOT/'enabled').touch()
            (r.ROOT/'security.lock').touch()
            (r.ROOT/'security-block').touch()
            self.assertEqual(self.m.check(True), 'inactive')
            cmd.assert_not_called()
            (r.ROOT/'security-block').unlink()
            (r.ROOT/'gateway-ip').write_text('192.0.2.1')
            (r.ROOT/'lease').write_text('192.0.2.2 99999999999')
            active = 'ActiveState=active\nInvocationID=' + 'a'*32
            cmd.side_effect = [active, '', active, '', active, '', active, '', active, '']
            self.assertEqual(self.m.check(True), 'warming')
            clock.return_value = 69
            self.assertEqual(self.m.check(True), 'waiting')
            clock.return_value = 70
            self.assertEqual(self.m.check(False), 'stalled')
            self.assertEqual(self.m.check(True), 'requested feeder restart')
            cmd.assert_called_with('/usr/bin/systemctl', '--job-mode=fail', 'try-restart', 'feeder-video.service', timeout=30)
            self.assertEqual(float(r.HISTORY.read_text()), 70)
            self.assertEqual(sum('try-restart' in c.args for c in cmd.call_args_list), 1)

    def test_standby_during_probe(self):
        with tempfile.TemporaryDirectory() as d, patch.object(r, 'ROOT', Path(d)), \
                patch.object(r, 'active', side_effect=['run', None]), patch.object(r, 'samples', return_value=2), \
                patch.object(r, 'endpoint', return_value=('192.0.2.1', '192.0.2.2')), patch.object(r, 'command', return_value='') as cmd:
            (r.ROOT/'security.lock').touch()
            self.m.identity = ('run', '192.0.2.2')
            self.m.last_data = r.time.monotonic() - 70
            self.assertEqual(self.m.check(True), 'state changed')
            self.assertEqual(cmd.call_count, 1)



class RecordingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.monitor = r.Monitor()
        self.video = root / 'video'
        self.video.mkdir()
        self.config = root / 'recording-watch'
        self.prefix = '020000000001_0_'
        self.config.write_text(f'{self.video}\n{self.prefix}\n')
        self.config.chmod(0o600)
        self.file = self.video / (self.prefix + 'one.ubv')
        self.file.write_bytes(b'a')
        (root / 'security.lock').touch()
        self.mock(r, 'ROOT', root)
        self.mock(r, 'HISTORY', root / 'history')
        self.active = self.mock(r, 'active', return_value='run')
        self.mock(r, 'endpoint', return_value=('192.0.2.1', '192.0.2.2'))
        self.clock = self.mock(r.time, 'monotonic')
        self.read = self.mock(r, 'samples')
        self.cmd = self.mock(r, 'command')

    def mock(self, *args, **kwargs):
        patcher = patch.object(*args, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def tick(self, t, restart=True, video=True):
        self.clock.return_value = t
        self.read.return_value = t
        self.cmd.return_value = ('0 0 192.0.2.1:1234 192.0.2.2:8554 bytes_received:' +
                                 str(t * 5000)) if video else ''
        return self.monitor.check(restart)

    def arm(self):
        self.assertEqual(self.tick(0), 'warming')
        self.file.write_bytes(b'aa')
        self.assertEqual(self.tick(15), 'healthy')

    def test_only_selected_camera_and_channel_can_prevent_restart(self):
        self.arm()
        for t in range(30, 135, 15):
            for name in ['020000000002_0_a.ubv', '020000000001_1_a.ubv', self.prefix + 'one.jpg']:
                with (self.video / name).open('ab') as other:
                    other.write(b'x')
            self.assertEqual(self.tick(t), 'recording unconfirmed')
        self.assertEqual(self.tick(135, restart=False), 'stalled')
        self.assertFalse(r.HISTORY.exists())
        self.assertEqual(self.tick(150), 'requested feeder restart')
        self.cmd.assert_called_with('/usr/bin/systemctl', '--job-mode=fail', 'try-restart', r.UNIT, timeout=30)
        self.active.return_value = 'new'
        self.assertEqual(self.tick(165), 'warming')
        self.assertEqual(self.tick(285), 'cooldown')
        self.assertEqual(self.tick(330), 'requested feeder restart')
        self.active.return_value = 'third'
        self.assertEqual(self.tick(345), 'warming')
        self.assertEqual(self.tick(500), 'cooldown')
        self.assertEqual(len(r.HISTORY.read_text().splitlines()), 2)

    def test_old_files_do_not_arm_monitor(self):
        self.assertEqual(self.tick(0), 'warming')
        self.assertEqual(self.tick(500), 'recording unconfirmed')
        self.assertFalse(r.HISTORY.exists())

    def test_rotation_and_retention(self):
        self.arm()
        rotated = self.video / (self.prefix + 'two.ubv')
        rotated.write_bytes(b'b')
        stamp = self.file.stat().st_mtime_ns + 1000000000
        os.utime(rotated, ns=(stamp, stamp))
        self.file.unlink()
        self.assertEqual(self.tick(135), 'healthy')
        rotated.write_bytes(b'bb')
        os.utime(rotated, ns=(stamp, stamp))
        self.assertEqual(self.tick(255), 'healthy')

    def test_missing_and_linked_files(self):
        self.arm()
        self.file.unlink()
        target = self.video / 'different.ubv'
        target.write_bytes(b'abc')
        self.file.symlink_to(target)
        self.assertEqual(self.tick(135), 'recording probe unavailable')
        self.assertEqual(self.tick(150, video=False), 'waiting')
        self.assertEqual(self.tick(195, video=False), 'requested feeder restart')

    def test_bad_config_does_not_restart(self):
        self.arm()
        self.config.chmod(0o666)
        self.assertEqual(self.tick(135), 'recording probe unavailable')
        self.config.chmod(0o600)
        for i, settings in enumerate(['relative\n' + self.prefix, str(self.video) + '\n', str(self.video) + '\n*']):
            self.config.write_text(settings)
            self.assertEqual(self.tick(300 + 15 * i), 'recording probe unavailable')
        self.config.unlink()
        self.assertEqual(self.tick(500), 'healthy')
        self.assertFalse(r.HISTORY.exists())

    def test_unrelated_probe_error_does_not_postpone_stall(self):
        self.arm()
        self.monitor.previous = None
        self.assertEqual(self.tick(120), 'warming')
        self.assertEqual(self.tick(135), 'requested feeder restart')

    def test_bare_camera_prefix_is_ambiguous(self):
        self.config.write_text(f'{self.video}\n020000000001_\n')
        self.tick(0)
        self.assertEqual(self.tick(15), 'recording probe unavailable')

    def test_touch_is_not_growth_and_empty_file_disarms(self):
        self.arm()
        self.file.touch()
        self.assertEqual(self.tick(135, restart=False), 'stalled')
        self.file.write_bytes(b'')
        self.assertEqual(self.tick(150), 'recording changed')
        self.assertFalse(r.HISTORY.exists())

    def test_scan_backoff_does_not_hide_rotation_at_restart(self):
        self.arm()
        self.assertEqual(self.tick(120), 'recording unconfirmed')
        new = self.video / (self.prefix + 'two.ubv')
        new.write_bytes(b'abc')
        stamp = self.file.stat().st_mtime_ns + 1000000000
        os.utime(new, ns=(stamp, stamp))
        self.assertEqual(self.tick(135), 'recording changed')
        self.assertFalse(r.HISTORY.exists())

    def test_transient_stop_preserves_retry_but_standby_disarms(self):
        (r.ROOT / 'enabled').touch()
        self.arm()
        self.assertEqual(self.tick(135), 'requested feeder restart')
        self.active.return_value = None
        self.assertEqual(self.tick(150), 'inactive')
        self.active.return_value = 'new'
        self.assertEqual(self.tick(165), 'warming')
        self.assertEqual(self.tick(315), 'requested feeder restart')
        self.active.return_value = None
        (r.ROOT / 'security-block').touch()
        self.assertEqual(self.tick(330), 'inactive')
        self.assertIsNone(self.monitor.recording.last_write)

    def test_linked_config_is_rejected(self):
        self.arm()
        other = self.config.rename(r.ROOT / 'other')
        self.config.symlink_to(other)
        self.assertEqual(self.tick(135), 'recording probe unavailable')
        self.assertFalse(r.HISTORY.exists())

    def test_check_waits_for_first_segment_without_restart(self):
        with patch.object(r.sys, 'argv', ['recovery.py', '--check']), \
                patch.object(r.Monitor, 'check', side_effect=[
                    'warming', 'recording probe unavailable', 'recording unconfirmed', 'healthy'
                ]) as check, patch.object(r.time, 'sleep'):
            self.clock.return_value = 10
            self.assertEqual(r.main(), 0)
            self.assertEqual([x.args for x in check.call_args_list], [(False,)] * 4)

    def test_growth_while_acquiring_lock(self):
        self.arm()
        self.mock(r.fcntl, 'flock', side_effect=lambda *args: self.file.write_bytes(b'abc'))
        self.assertEqual(self.tick(135), 'recording changed')
        self.assertFalse(r.HISTORY.exists())

    def test_standby_during_stall(self):
        self.arm()
        self.active.side_effect = ['run', None]
        self.assertEqual(self.tick(135), 'state changed')
        self.assertFalse(r.HISTORY.exists())


if __name__ == '__main__':
    unittest.main()
