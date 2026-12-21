"""Check the dedicated gateway's continuous recording stream every 15 seconds."""
import fcntl
import http.client
import ipaddress
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path('/data/feeder-video')
HISTORY = Path('/run/feeder-recovery/attempts')
UNIT = 'feeder-video.service'
INTERVAL = 15
STATUS = b'<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"><s:Body><GetMotionStatus/></s:Body></s:Envelope>'


def command(*args, timeout=5):
    return subprocess.check_output(args, timeout=timeout, stderr=subprocess.DEVNULL, text=True)


def active():
    if not (ROOT / 'enabled').is_file() or (ROOT / 'security-block').exists():
        return None
    props = command('/usr/bin/systemctl', 'show', '-p', 'ActiveState', '-p', 'InvocationID', UNIT)
    fields = dict(line.split('=', 1) for line in props.splitlines())
    invocation = fields.get('InvocationID', '')
    if fields.get('ActiveState') == 'active' and re.fullmatch('[0-9a-f]{32}', invocation):
        return invocation
    return None


def endpoint():
    host = ipaddress.IPv4Address((ROOT / 'gateway-ip').read_text().strip())
    lease = (ROOT / 'lease').read_text().split()
    peer = ipaddress.IPv4Address(lease[0])
    if len(lease) != 2 or not lease[1].isdigit() or int(lease[1]) <= time.clock_gettime(time.CLOCK_BOOTTIME):
        raise ValueError("expired lease")
    network = ipaddress.IPv4Network((host, 24), strict=False)
    if host != network[1] or peer not in network or peer in (network[0], host, network[-1]):
        raise ValueError('invalid lease')
    return str(host), str(peer)


def counters(rows, host, peer):
    result = {}
    for row in rows.splitlines():
        fields = row.split()
        if len(fields) < 4 or fields[3] != peer + ':8554':
            raise ValueError('unexpected socket')
        if not fields[2].startswith(host + ":"):
            continue
        count = re.search(r'\bbytes_received:(\d+)\b', row)
        result[fields[2]] = int(count[1]) if count else 0
    return result


def samples(peer):
    conn = http.client.HTTPConnection(peer, 1984, timeout=2)
    try:
        conn.request('POST', '/onvif/events', STATUS, {'Content-Type': 'application/soap+xml'})
        response = conn.getresponse()
        match = re.search(rb'<Status subscribers="[1-9][0-9]*" samples="([0-9]{1,18})"', response.read(4096))
        if response.status == 200 and match:
            return int(match[1])
    except (OSError, http.client.HTTPException):
        pass
    finally:
        conn.close()
    return None


class Recording:
    """Track only file metadata for the selected camera, including file rotation."""

    def __init__(self):
        self.reset()

    def reset(self, target=None):
        self.target = target
        self.next_scan = 0
        self.current = self.progress = self.last_write = None

    @staticmethod
    def fingerprint(st):
        if stat.S_ISREG(st.st_mode) and st.st_size > 0:
            return st.st_mtime_ns, st.st_ino, st.st_size

    def latest(self, directory, prefix, now, force):
        # Healthy recordings normally cost one stat, even with a long retention period.
        if self.current is not None:
            try:
                current = self.fingerprint(self.current.lstat())
                if current and current[0] >= self.progress[0] and current[2] > self.progress[2]:
                    return current, self.current
            except FileNotFoundError:
                pass
        # Limit scans during long gaps. Always rescan before restarting.
        if not force and now < self.next_scan:
            return self.progress, self.current
        self.next_scan = now + 45
        newest, path = None, None
        with os.scandir(directory) as entries:
            for entry in entries:
                if not entry.name.startswith(prefix) or not entry.name.endswith('.ubv'):
                    continue
                try:
                    value = self.fingerprint(entry.stat(follow_symlinks=False))
                except FileNotFoundError:
                    continue
                if value and (not newest or value > newest):
                    newest, path = value, Path(entry.path)
        return newest, path

    def observe(self, now, force=False):
        config = ROOT / 'recording-watch'
        try:
            fd = os.open(config, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            self.reset()
            return 'disabled'
        with os.fdopen(fd, 'rb') as stream:
            st = os.fstat(stream.fileno())
            if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid()
                    or st.st_mode & 0o022 or st.st_size > 4096):
                raise ValueError('unsafe recording configuration')
            settings = stream.read(4097).decode().splitlines()
        if len(settings) != 2 or not Path(settings[0]).is_absolute() or not re.fullmatch(
                r'(?:[a-fA-F0-9]{12}|[a-fA-F0-9]{24})[_-](?:[a-zA-Z0-9]+[_-])+', settings[1]):
            raise ValueError('recording configuration')
        if self.target != settings:
            self.reset(settings)
        value, path = self.latest(*settings, now, force)
        if not value:
            self.current = self.progress = self.last_write = None
            return 'unavailable'
        before = self.progress
        self.current, self.progress = path, value
        if before is None:
            return 'warming'
        # Old recordings alone must never arm the restart trigger.
        # Inode numbers don't tell us which of two simultaneous files came first.
        rotated = value[1] != before[1] and value[0] > before[0]
        grew = value[1] == before[1] and value[2] > before[2] and value[0] >= before[0]
        if rotated or grew:
            self.last_write = now
            return 'advancing'
        if self.last_write is None:
            return 'waiting'
        return 'stalled' if now - self.last_write >= 120 else 'waiting'


class Monitor:
    def __init__(self):
        self.identity = self.previous = self.frames = None
        self.last_data = self.last_frame = 0
        self.restarts = []
        self.status = None
        self.recording = Recording()
        self.reason = None

    def disk(self, now, force=False):
        try:
            return self.recording.observe(now, force)
        except (OSError, ValueError):
            self.recording = Recording()
            return 'unavailable'

    def observe(self, identity, counts, frames, now):
        if identity != self.identity or self.previous is None:
            self.identity, self.previous, self.frames = identity, counts, frames
            self.last_data = self.last_frame = now
            return 'warming'
        # A new socket needs its own baseline. Keepalives alone are a few bytes.
        flowing = any(count - self.previous.get(key, count) >= 4096 for key, count in counts.items())
        decoding = frames is not None and self.frames is not None and frames > self.frames
        # No sample count is available without a PullPoint subscriber.
        # Only act on a frozen counter while the detector is subscribed.
        if frames is None or self.frames is None or frames != self.frames:
            self.last_frame = now
        self.previous, self.frames = counts, frames
        if flowing:
            self.last_data = now
            if now - self.last_frame < 90:
                return 'healthy' if decoding else 'video traffic only'
        elif now - self.last_data < 60 and now - self.last_frame < 90:
            return 'waiting'
        self.reason = 'video traffic' if now - self.last_data >= 60 else 'motion samples'
        return self.limit(now)

    def limit(self, now):
        self.restarts = [t for t in self.restarts if now - t < 1800]
        if len(self.restarts) >= 2 or (self.restarts and now - self.restarts[-1] < 180):
            return 'cooldown'
        return 'stalled'

    def record_attempt(self):
        self.restarts.append(time.monotonic())
        pending = HISTORY.with_suffix('.new')
        pending.write_text(''.join(f'{stamp}\n' for stamp in self.restarts))
        os.replace(pending, HISTORY)

    def check(self, allow_restart):
        run = active()
        if not run:
            # A brief stop during a restart differs from disabling the camera.
            if not (ROOT / 'enabled').is_file() or (ROOT / 'security-block').exists():
                self.recording.reset()
            self.previous = None
            return 'inactive'
        host, peer = endpoint()
        rows = command('/usr/bin/ss', '-ntHiO', 'state', 'established', '( dst ' + peer + ' and dport = :8554 )')
        identity = run, peer
        counts, frames = counters(rows, host, peer), samples(peer)
        now = time.monotonic()
        # A feeder restart needs time to reconnect. Keep the verified camera
        # armed for a bounded retry if the first restart did not restore writes.
        if self.identity != identity and self.recording.last_write is not None:
            self.recording.last_write = now
        result = self.observe(identity, counts, frames, now)
        storage = self.disk(now)
        if storage == 'stalled' and result not in ('stalled', 'cooldown'):
            self.reason = 'recording'
            result = self.limit(now)
        elif storage == 'unavailable' and result in ('healthy', 'video traffic only'):
            result = 'recording probe unavailable'
        elif storage in ('warming', 'waiting') and result in ('healthy', 'video traffic only'):
            result = 'recording unconfirmed'

        if result == 'stalled' and allow_restart:
            with (ROOT / 'security.lock').open('rb') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if active() != run or endpoint() != (host, peer):
                    self.previous = None
                    return 'state changed'
                if self.reason == 'recording' and self.disk(time.monotonic(), force=True) != 'stalled':
                    return 'recording changed'
                print('recovery trigger: ' + self.reason, flush=True)
                self.record_attempt()
                self.previous = None
                command('/usr/bin/systemctl', '--job-mode=fail', 'try-restart', UNIT, timeout=30)
                return 'requested feeder restart'
        return result


def main():
    monitor = Monitor()
    check = sys.argv[1:] == ['--check']
    if not check and len(sys.argv) != 1:
        return 2
    if not check and HISTORY.exists():
        monitor.restarts = [float(t) for t in HISTORY.read_text().splitlines()]
    deadline = time.monotonic() + 125
    while True:
        try:
            status = monitor.check(not check)
        except (ValueError, IndexError, OSError, subprocess.SubprocessError) as err:
            monitor.previous = None
            status = 'probe unavailable: ' + type(err).__name__
        if monitor.status != status:
            print(status, flush=True)
            monitor.status = status
        if check:
            pending = ('warming', 'recording unconfirmed', 'recording probe unavailable')
            if status not in pending or time.monotonic() >= deadline:
                return 0 if status == 'healthy' else 1
            time.sleep(5)
        else:
            time.sleep(INTERVAL)


if __name__ == '__main__':
    sys.exit(main())
