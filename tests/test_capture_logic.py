"""Windows capture logic, exercised with a fake `soundcard` module (real WASAPI needs real Windows)."""
import asyncio
import struct
import sys
import threading
import time
import types

import numpy as np
import pytest

import server as srv
import surround as sr


class FakeRecorder:
    """Behaves like WASAPI loopback: the sound card produces one 10 ms packet (480 frames) per 10 ms in real
    time and record(numframes=None) blocks until the next one is complete; `silent_after`/`silent_for` make
    that take longer (nothing is delivered), as Windows does when nothing is playing."""

    PACKET = 480

    def __init__(self, bridge, channels, silent_after=None, silent_for=0.0):
        self.bridge, self.channels = bridge, channels
        self.silent_after, self.silent_for, self.n = silent_after, silent_for, 0
        self.due = time.perf_counter()                            # when the next packet is complete

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def record(self, numframes=None):
        n = numframes or self.PACKET
        self.n += 1
        if self.silent_after is not None and self.n == self.silent_after:
            self.due += self.silent_for                           # Windows is silent: nothing arrives
        else:
            self.due += n / 48000
        self.bridge.stop_flag.wait(max(0.0, self.due - time.perf_counter()))
        if self.bridge.stop_flag.is_set():
            return None
        # channel i carries the constant 0.1 * (i + 1)
        return np.tile(0.1 * (np.arange(len(self.channels)) + 1), (n, 1))


class FakeMic:
    def __init__(self, bridge, name, channels, fail_above=None, loopback=True, **rec_kw):
        self.bridge, self.name, self.channels, self.isloopback = bridge, name, channels, loopback
        self.fail_above, self.id, self.rec_kw = fail_above, "dev-1", rec_kw
        self.opened = []

    def recorder(self, samplerate, channels, blocksize):
        self.opened.append(list(channels))
        if self.fail_above is not None and len(channels) > self.fail_above:
            raise RuntimeError("device does not support this channel count")
        return FakeRecorder(self.bridge, channels, **self.rec_kw)


def fake_soundcard(bridge, channels, **kw):
    mic = FakeMic(bridge, "扬声器 (Fake Audio)", channels, **kw)
    speaker = types.SimpleNamespace(name=mic.name, id="dev-1", channels=channels)
    sc = types.ModuleType("soundcard")
    sc.default_speaker = lambda: speaker
    sc.get_microphone = lambda id, include_loopback=False: mic
    sc.all_microphones = lambda include_loopback=False: [mic]
    sc.all_speakers = lambda: [speaker]
    sc.default_microphone = lambda: types.SimpleNamespace(name="Fake Mic")
    return sc, mic


class Loop:
    """Collects what the capture thread hands to the asyncio thread."""

    def __init__(self):
        self.packets = []

    def call_soon_threadsafe(self, fn, *args):
        if getattr(fn, "__name__", "") == "publish" or (args and isinstance(args[0], dict)):
            self.packets.append(args[0])


HEARD = frozenset(("FL", "FR", "SL", "SR", "REAR"))     # packets are only built for roles with a device


def run_capture(monkeypatch, channels, run_for=0.3, **kw):
    b = srv.StereoBridge("123456", False, renderer=sr.ChannelBedRenderer(center_mix=False))
    b.loop = Loop()
    b.listening = HEARD
    sc, mic = fake_soundcard(b, channels, **kw)
    monkeypatch.setitem(sys.modules, "soundcard", sc)
    timer = threading.Timer(run_for, b.stop_flag.set)
    timer.start()
    b.capture()
    timer.cancel()
    return b, mic


def rear_values(packet):
    # last frame of the packet: the stream's first few ms are faded in (no click when capture starts)
    pcm = np.frombuffer(packet["REAR"][12:], dtype="<i2")
    return int(pcm[-2]), int(pcm[-1])


@pytest.mark.parametrize("channels,layout,real", [(2, "stereo", False), (4, "quad", True),
                                                  (6, "5.1", True), (8, "7.1", True)])
def test_default_device_channel_count_selects_mode(monkeypatch, channels, layout, real):
    b, mic = run_capture(monkeypatch, channels)
    assert b.error is None
    assert mic.opened[0] == list(range(channels))          # opens exactly what the device has, never more
    assert b.source.layout == layout and b.source.real_surround is real
    assert b.source.to_dict()["atmos"] is False
    assert b.loop.packets, "audio must have been published"


def test_stereo_device_gives_silent_rear(monkeypatch):
    b, _ = run_capture(monkeypatch, 2)
    sl, sr_ = rear_values(b.loop.packets[0])
    assert sl == 0 and sr_ == 0
    fl = np.frombuffer(b.loop.packets[0]["FL"][12:], dtype="<i2")[-1]
    assert abs(int(fl) - int(0.1 * 32767)) <= 1


def test_5_1_device_rear_channels_are_the_real_back_channels(monkeypatch):
    b, _ = run_capture(monkeypatch, 6)
    # constants: FL .1 FR .2 FC .3 LFE .4 BL .5 BR .6 ; centre fold disabled in this fixture
    sl, sr_ = rear_values(b.loop.packets[0])
    assert abs(sl - int(0.5 * 32767)) <= 1 and abs(sr_ - int(0.6 * 32767)) <= 1


def test_7_1_device(monkeypatch):
    b, _ = run_capture(monkeypatch, 8)
    # BL .5 BR .6 SL .7 SR .8 with side fold on: rear = (back + 0.707*side) / (1 + 0.707) when centre fold is off
    sl, sr_ = rear_values(b.loop.packets[0])
    assert sl > int(0.5 * 32767) * 0.9 and sr_ > int(0.6 * 32767) * 0.9


def test_falls_back_to_stereo_with_an_honest_note(monkeypatch):
    b, mic = run_capture(monkeypatch, 6, fail_above=2)
    assert mic.opened == [[0, 1, 2, 3, 4, 5], [0, 1]]
    assert b.source.layout == "stereo" and b.source.real_surround is False
    assert "无法以多声道打开" in b.source.note and "后置声道没有信号" in b.source.note
    assert not rear_values(b.loop.packets[0])[0] and not rear_values(b.loop.packets[0])[1]


def test_no_default_device_reports_error(monkeypatch):
    b = srv.StereoBridge("123456", False)
    b.loop = Loop()
    sc = types.ModuleType("soundcard")
    sc.default_speaker = lambda: None
    monkeypatch.setitem(sys.modules, "soundcard", sc)
    b.capture()
    assert "没有默认播放设备" in b.error


def test_probe_reports_stereo_limit_and_surround_ok(monkeypatch, capsys):
    b = srv.StereoBridge("123456", False)
    for ch, expect_in, expect_out in ((2, "只能得到普通立体声", "可以提取真实的后置声道"),
                                      (6, "可以提取真实的后置声道", "只能得到普通立体声")):
        sc, _ = fake_soundcard(b, ch)
        monkeypatch.setitem(sys.modules, "soundcard", sc)
        assert srv.probe() == 0
        out = capsys.readouterr().out
        assert expect_in in out and expect_out not in out
        assert f"{ch} 声道" in out


def test_native_channels_helper():
    assert srv.native_channels(types.SimpleNamespace(channels=6), None) == 6
    assert srv.native_channels(types.SimpleNamespace(channels=[0, 1, 2, 3]), None) == 4
    assert srv.native_channels(types.SimpleNamespace(), types.SimpleNamespace(channels=8)) == 8
    assert srv.native_channels(types.SimpleNamespace(), types.SimpleNamespace()) == 2


def test_play_test_plays_each_native_channel(monkeypatch, capsys):
    played = []

    class Player:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def play(self, data):
            played.append(data)

    b = srv.StereoBridge("123456", False)
    sc, _ = fake_soundcard(b, 4)
    sc.default_speaker = lambda: types.SimpleNamespace(name="Fake", id="1", channels=4,
                                                       player=lambda samplerate, channels: Player())
    monkeypatch.setitem(sys.modules, "soundcard", sc)
    assert srv.play_test() == 0
    tones = [d for d in played if d.any()]
    assert len(tones) == 8                                  # 4 channels x 2 rounds
    for k, d in enumerate(tones[:4]):
        assert [bool(d[:, c].any()) for c in range(4)] == [c == k for c in range(4)]   # one channel at a time
    assert "FL" in capsys.readouterr().out


# ----------------------------------------------------------------------------- silence handling
def frame_stream(b):
    out = []
    for pkt in b.loop.packets:
        first, ms = struct.unpack("<Id", pkt["FL"][:12])
        out.append((first, ms, np.frombuffer(pkt["FL"][12:], dtype="<i2")))
    return out


def test_stream_stays_steady_when_windows_goes_silent(monkeypatch):
    """Loopback delivers nothing for 0.4 s: the bridge must keep emitting 20 ms blocks on a steady clock
    (silence in between), so frame indices and timestamps stay consistent for the phones."""
    b, _ = run_capture(monkeypatch, 4, run_for=1.0, silent_after=8, silent_for=0.4)
    stream = frame_stream(b)
    assert len(stream) >= 35                                  # ~50 per second, minus scheduler jitter
    for (f0, t0, d0), (f1, t1, d1) in zip(stream, stream[1:]):
        assert f1 == f0 + 960 == f0 + len(d0)                 # frame indices are contiguous
        assert 5 < t1 - t0 < 80                               # timestamps advance in real time
    assert stream[0][2].any(), "the stream must start with real audio"
    silent = [d for _, _, d in stream if not d.any()]
    assert len(silent) >= 10, "silence must have been filled in while Windows delivered nothing"
    assert stream[-1][2].any(), "audio resumes after the silence"
    span_ms = stream[-1][1] - stream[0][1]
    assert abs(span_ms - 1000 * (len(stream) - 1) * 960 / 48000) < 60       # no time drift between index and clock


def test_test_tones_work_while_the_pc_is_silent(monkeypatch):
    b = srv.StereoBridge("123456", False)
    b.loop = Loop()
    b.listening = HEARD
    sc, mic = fake_soundcard(b, 4, silent_after=2, silent_for=2.0)        # silent for the whole test
    monkeypatch.setitem(sys.modules, "soundcard", sc)
    timer = threading.Timer(0.8, b.stop_flag.set)
    timer.start()
    threading.Timer(0.15, lambda: b.schedule_test("SR")).start()
    b.capture()
    timer.cancel()
    energy = {ch: 0.0 for ch in ("FL", "FR", "SL", "SR")}
    for pkt in b.loop.packets:
        for ch in energy:
            energy[ch] += float(np.abs(np.frombuffer(pkt[ch][12:], dtype="<i2").astype(float)).sum())
    # the constants (0.1..0.4) play first; after silence starts only the injected SR tone adds energy
    late = b.loop.packets[-10:]
    assert any(np.frombuffer(p["SR"][12:], dtype="<i2").any() for p in late) or energy["SR"] > energy["SL"]
    assert not any(np.frombuffer(p["FL"][12:], dtype="<i2").any() for p in late), "only SR may sound"


def test_capture_error_is_reported_when_the_device_fails(monkeypatch):
    class Boom(FakeRecorder):
        def record(self, numframes):
            if self.n >= 3:
                raise OSError("device removed")
            return super().record(numframes)

    b = srv.StereoBridge("123456", False)
    b.loop = Loop()
    sc, mic = fake_soundcard(b, 2)
    mic.recorder = lambda samplerate, channels, blocksize: Boom(b, channels)
    monkeypatch.setitem(sys.modules, "soundcard", sc)
    b.capture()
    assert "device removed" in b.error


def test_reader_rests_only_after_a_packet_it_had_to_wait_for(monkeypatch):
    """SoundCard's record() polls the sound card about once per millisecond.  After a packet that had to be
    waited for, the next one is a whole device period (10 ms) away, so the reader rests for half of it
    instead of polling; while there is a backlog it must not rest at all."""
    class Counting(FakeRecorder):
        deviceperiod = (0.01, 0.003)                              # SoundCard: (default, minimum) seconds

        def __init__(self, bridge, channels, wait):
            super().__init__(bridge, channels)
            self.wait = wait

        def record(self, numframes=None):
            self.n += 1
            if self.wait:
                self.bridge.stop_flag.wait(self.wait)             # the packet completes 5 ms after being asked for
            return None if self.bridge.stop_flag.is_set() else np.zeros((480, len(self.channels)))

    calls = {}
    for wait in (0.005, 0.0):
        b = srv.StereoBridge("123456", False)
        b.loop = Loop()
        sc, mic = fake_soundcard(b, 2)
        recorder = Counting(b, [0, 1], wait)
        mic.recorder = lambda samplerate, channels, blocksize: recorder
        monkeypatch.setitem(sys.modules, "soundcard", sc)
        timer = threading.Timer(0.4, b.stop_flag.set)
        timer.start()
        b.capture()
        timer.cancel()
        calls[wait] = recorder.n
    assert 10 < calls[0.005] < 60, calls        # 5 ms wait + 5 ms rest per packet; ~80 if it kept polling
    assert calls[0.0] > 150, calls              # a backlog is drained at full speed


def test_clock_map_restarts_after_a_time_jump():
    c = sr.ClockMap(alpha=0.02)
    for k in range(50):
        c.update(k * 960, 1000.0 + k * 20.0)
    c.update(50 * 960, 1000.0 + 50 * 20.0 + 5000.0)          # PC slept / long stall: 5 s jump
    assert abs(c.ms_at(50 * 960) - (1000.0 + 50 * 20.0 + 5000.0)) < 1.0
