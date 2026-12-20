"""Simulate recorder outages without touching a camera or running systemctl."""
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


if __name__ == '__main__':
    unittest.main()
