"""Server logic tests: the REAL StereoBridge class driven through its real websocket handler
over in-memory transports (uses tests/aiohttp_stub.py only when aiohttp is not installed)."""
import asyncio
import contextvars
import json
import struct
import time

import numpy as np
import pytest

import aiohttp_stub
import server as srv
import surround as sr

RATE = sr.RATE


class Rec:
    """In-memory websocket client side: records everything the server sends."""

    def __init__(self):
        self.sent, self.closed, self.ws = [], False, None

    def send(self, payload):
        self.sent.append(payload)

    def close(self):
        self.closed = True

    def msgs(self, kind=None):
        out = [json.loads(x) for x in self.sent if isinstance(x, str)]
        return [m for m in out if kind is None or m.get("type") == kind]

    def audio(self):
        return [x for x in self.sent if isinstance(x, (bytes, bytearray))]

    def say(self, **obj):
        self.ws.feed_text(json.dumps(obj))


class Req:
    def __init__(self, ip):
        self.remote = ip


async def connect(bridge, ip, role, pin=None, **extra):
    rec = Rec()
    ctx = contextvars.copy_context()
    ctx.run(aiohttp_stub.NEXT_TRANSPORT.set, rec)
    task = asyncio.create_task(bridge.handle_ws(Req(ip)), context=ctx)
    for _ in range(5):
        await asyncio.sleep(0)
    rec.say(type="join", pin=bridge.pin if pin is None else pin, role=role, **extra)
    await asyncio.sleep(0.02)
    return rec, task


def make(demo=True, **kw):
    b = srv.StereoBridge("123456", demo, **kw)
    b.loop = asyncio.get_running_loop()
    return b


def run(coro):
    return asyncio.run(coro)


def decode(pkt):
    first, ms = struct.unpack("<Id", pkt[:12])
    return first, ms, np.frombuffer(pkt[12:], dtype="<i2")


async def push(bridge, frames, ms=1000.0):
    await asyncio.to_thread(bridge.push_samples, frames, ms)
    await asyncio.sleep(0.05)


def const_block(channels, n=960):
    return np.tile(0.1 * (np.arange(channels) + 1), (n, 1)).astype(np.float32)


# ----------------------------------------------------------------------------- joining
def test_join_roles_aliases_and_control():
    async def go():
        b = make()
        got = {}
        for ip, role in (("10.0.0.1", "FL"), ("10.0.0.2", "R"), ("10.0.0.3", "REAR"),
                         ("10.0.0.4", "CONTROL"), ("10.0.0.5", "L")):
            got[role] = (await connect(b, ip, role, device="测试设备"))[0]
        assert got["FL"].msgs("hello")[0]["role"] == "FL"
        assert got["R"].msgs("hello")[0]["role"] == "FR"          # protocol-v1 alias
        assert got["L"].msgs("hello")[0]["role"] == "FL"
        rear = got["REAR"].msgs("hello")[0]
        assert rear["role"] == "REAR" and rear["channels"] == 2
        assert got["FL"].msgs("hello")[0]["channels"] == 1
        assert len(b.clients) == 4 and len(b.controllers) == 1
        assert got["CONTROL"].msgs("state"), "control panel receives a state snapshot immediately"
        assert got["FL"].msgs("hello")[0]["config"]["source"]["atmos"] is False
    run(go())


def test_bad_role_pin_and_lockout():
    async def go():
        b = make()
        rec, _ = await connect(b, "10.0.0.9", "SIDE")
        assert rec.msgs("error") and rec.closed
        rec, _ = await connect(b, "10.0.0.9", "FL", pin="000000")
        assert "配对码" in rec.msgs("error")[0]["message"]
        # a non-ASCII PIN used to raise TypeError inside hmac.compare_digest
        rec, _ = await connect(b, "10.0.0.9", "FL", pin="配对码")
        assert rec.msgs("error")
        for _ in range(3):
            await connect(b, "10.0.0.9", "FL", pin="111111")
        rec, _ = await connect(b, "10.0.0.9", "FL")                # correct PIN, but locked out now
        assert "尝试次数过多" in rec.msgs("error")[0]["message"]
        assert not b.clients
        rec, _ = await connect(b, "10.0.0.10", "FL")               # other IP unaffected
        assert rec.msgs("hello")
    run(go())


# ----------------------------------------------------------------------------- routing
def test_quad_source_routes_four_independent_channels():
    async def go():
        b = make()
        b.set_source(4)
        recs = {r: (await connect(b, f"10.0.1.{i}", r))[0] for i, r in enumerate(("FL", "FR", "SL", "SR", "REAR"))}
        await push(b, const_block(4))
        val = {r: decode(rec.audio()[-1])[2] for r, rec in recs.items()}
        for role, expect in (("FL", 0.1), ("FR", 0.2), ("SL", 0.3), ("SR", 0.4)):
            assert (np.abs(val[role] - int(expect * 32767)) <= 1).all(), role
        rear = val["REAR"]
        assert len(rear) == 2 * 960
        assert (np.abs(rear[0::2] - int(0.3 * 32767)) <= 1).all()   # SL on even samples
        assert (np.abs(rear[1::2] - int(0.4 * 32767)) <= 1).all()   # SR on odd samples
        assert b.source.real_surround and b.source.to_dict()["atmos"] is False
    run(go())


def test_5_1_source_uses_real_surround_channels():
    async def go():
        b = make(renderer=sr.ChannelBedRenderer(center_mix=False))
        b.set_source(6)
        rear, _ = await connect(b, "10.0.2.1", "REAR")
        fl, _ = await connect(b, "10.0.2.2", "FL")
        await push(b, const_block(6))                  # FL .1 FR .2 FC .3 LFE .4 BL .5 BR .6
        r = decode(rear.audio()[-1])[2]
        assert abs(int(r[0]) - int(0.5 * 32767)) <= 1 and abs(int(r[1]) - int(0.6 * 32767)) <= 1
        assert abs(int(decode(fl.audio()[-1])[2][0]) - int(0.1 * 32767)) <= 1
    run(go())


def test_stereo_source_never_fakes_rear():
    async def go():
        b = make()
        b.set_source(2)
        rear, _ = await connect(b, "10.0.3.1", "REAR")
        sl, _ = await connect(b, "10.0.3.2", "SL")
        fl, _ = await connect(b, "10.0.3.3", "FL")
        rng = np.random.default_rng(5)
        left = rng.uniform(-0.5, 0.5, 960).astype(np.float32)
        await push(b, np.column_stack((left, -left)))            # strongly out-of-phase content (L-R != 0)
        assert not decode(rear.audio()[-1])[2].any()
        assert not decode(sl.audio()[-1])[2].any()
        assert decode(fl.audio()[-1])[2].any()
        cfg = fl.msgs("hello")[0]["config"]["source"]
        assert cfg["real_surround"] is False and "普通立体声" in cfg["note"]
    run(go())


def test_gain_mute_clamp_and_untrusted_input():
    async def go():
        b = make()
        b.set_source(4)
        fl, _ = await connect(b, "10.0.4.1", "FL")
        ctl, _ = await connect(b, "10.0.4.2", "CONTROL")
        ctl.say(type="set", gain={"FL": 0.5, "FR": 9, "XX": 1, "SL": "loud"}, mute={"SR": True, "SL": "yes"},
                trim={"FL": 1000, "FR": float("nan")}, delay=5000)
        await asyncio.sleep(0.05)
        s = b.settings
        assert s.gain["FL"] == 0.5 and s.gain["FR"] == srv.GAIN_MAX and s.gain["SL"] == 1.0
        assert s.mute["SR"] is True and s.mute["SL"] is False
        assert s.trim["FL"] == srv.TRIM_LIMIT and s.trim["FR"] == 0
        assert s.delay_ms == srv.DELAY_MAX
        await push(b, const_block(4))
        # the new gain is reached within 5 ms (ramped, no click), so check the end of the block
        assert abs(int(decode(fl.audio()[-1])[2][-1]) - int(0.1 * 0.5 * 32767)) <= 1
        sr_peer, _ = await connect(b, "10.0.4.3", "SR")
        await push(b, const_block(4))
        assert not decode(sr_peer.audio()[-1])[2].any()          # muted
        cfgs = fl.msgs("config")
        assert cfgs[-1]["delay"] == srv.DELAY_MAX and cfgs[-1]["trims"]["FL"] == srv.TRIM_LIMIT
        ctl.say(type="reset")
        await asyncio.sleep(0.05)
        assert s.gain["FL"] == 1.0 and s.trim["FL"] == 0 and not any(s.mute.values())
        assert fl.msgs("config")[-1]["snap"] is True
    run(go())


def test_settings_persist(tmp_path):
    p = tmp_path / "s.json"
    a = srv.Settings(p)
    a.apply({"delay": 700, "auto": False, "gain": {"SL": 0.8}, "trim": {"SR": -35}, "mute": {"FR": True}})
    a.save()
    b = srv.Settings(p)
    assert b.delay_ms == 700 and b.auto_buffer is False and b.gain["SL"] == 0.8
    assert b.trim["SR"] == -35 and b.mute["FR"] is True
    p.write_text("not json")
    assert srv.Settings(p).delay_ms == 450                       # corrupt file is ignored, not fatal


# ----------------------------------------------------------------------------- only what somebody hears
def test_only_the_packets_of_connected_roles_are_built():
    async def go():
        b = make()
        b.set_source(4)
        built = []
        publish = b.publish
        b.publish = lambda packets: (built.append(set(packets)), publish(packets))[1]
        await push(b, const_block(4))                                 # nobody is connected
        assert built == [] and b.frames_sent == 1                     # still counted (/health packets_captured)
        assert b.frame_cursor == 960 and b.clock.ms_at(960) == pytest.approx(1020.0)
        await connect(b, "10.0.11.1", "CONTROL")                      # a control panel is not a listener...
        await push(b, const_block(4), 1020.0)
        assert built == []
        assert b.state_payload()["levels"]["SR"] == pytest.approx(0.4, abs=0.01)     # ...but its meters work
        fl, _ = await connect(b, "10.0.11.2", "FL")
        rear, _ = await connect(b, "10.0.11.3", "REAR")
        await push(b, const_block(4), 1040.0)
        assert built == [{"FL", "REAR"}]
        assert decode(fl.audio()[-1])[0] == 1920 and len(decode(rear.audio()[-1])[2]) == 2 * 960
        fr, _ = await connect(b, "10.0.11.4", "FR")                   # a newcomer is served from the next block
        await push(b, const_block(4), 1060.0)
        assert built[-1] == {"FL", "FR", "REAR"} and decode(fr.audio()[0])[0] == 2880
        assert abs(int(decode(fr.audio()[0])[2][-1]) - int(0.2 * 32767)) <= 1
        for rec in (fl, fr, rear):
            rec.ws.feed_close()
        await asyncio.sleep(0.05)
        assert not b.clients and not b.listening
        await push(b, const_block(4), 1080.0)
        assert len(built) == 2 and b.frames_sent == 5                 # everybody left: nothing is packed again
    run(go())


def test_a_device_that_joined_after_a_block_was_packed_waits_for_the_next_one():
    async def go():
        b = make()
        fl, _ = await connect(b, "10.0.12.1", "FL")
        fr, _ = await connect(b, "10.0.12.2", "FR")
        b.publish(sr.pack_roles(np.zeros((960, 6), dtype=np.float32), 0, 0.0, {"FL"}))   # packed before FR joined
        await asyncio.sleep(0.05)
        assert len(fl.audio()) == 1 and not fr.audio()
    run(go())


def test_meters_and_soft_clip_see_what_is_added_after_the_limiter():
    """The limiter's measurement is reused for the level meters and the clip guard - but a test tone and a
    smoothed seam change the block after the limiter has looked at it."""
    async def go():
        b = make()
        b.set_source(4)
        fl, _ = await connect(b, "10.0.13.1", "FL")
        loud = np.full((960, 4), 0.88, dtype=np.float32)              # just below the limiter's ceiling
        await push(b, loud)
        b.add_injection(sr.ALL_INDEX["FL"], b.frame_cursor, np.full(960, 0.1, dtype=np.float32))
        b.state_payload()                                             # read (and reset) the meters
        await push(b, loud, 1020.0)                                   # 0.88 + 0.1 = 0.98: above the soft knee
        pcm = decode(fl.audio()[-1])[2].astype(np.int32)
        assert 0.95 * 32767 < pcm.max() < 0.975 * 32767               # rounded off by the soft clip (0.966)
        levels = b.state_payload()["levels"]
        assert 0.95 < levels["FL"] < 0.975 and levels["FR"] == pytest.approx(0.88, abs=0.001)
        await asyncio.to_thread(b.push_samples, np.zeros((960, 4), dtype=np.float32), 1040.0, True)   # a seam
        assert b.state_payload()["levels"]["FR"] > 0.5                # the fade-out of the seam is on the meter
    run(go())


# ----------------------------------------------------------------------------- audio clock
def test_clock_sync_replies_use_the_audio_clock():
    async def go():
        b = make()
        fl, _ = await connect(b, "10.0.14.1", "FL")
        before = srv.audio_clock() * 1000
        fl.say(type="sync", id=7)
        await asyncio.sleep(0.02)
        reply = fl.msgs("sync")[-1]
        assert reply["id"] == 7 and before <= reply["t1"] <= reply["t2"] <= srv.audio_clock() * 1000
    run(go())


def test_audio_clock_can_resolve_much_less_than_one_block():
    """time.monotonic() only advances every 15.6 ms on Windows before Python 3.13: a 20 ms block paced with
    it leaves up to 15 ms late, and a clock-sync reply stamped with it is up to 15 ms stale."""
    steps, last, end = [], srv.audio_clock(), time.perf_counter() + 0.05
    while time.perf_counter() < end:
        now = srv.audio_clock()
        if now != last:
            steps.append(now - last)
            last = now
    assert len(steps) > 200 and sorted(steps)[len(steps) // 2] < 0.0005      # more than 200 readings in 50 ms
    assert all(step > 0 for step in steps)                                   # and it never runs backwards


# ----------------------------------------------------------------------------- test tones
def test_system_test_tone_hits_only_the_requested_channel():
    async def go():
        b = make()
        b.set_source(4)
        recs = {r: (await connect(b, f"10.0.5.{i}", r))[0] for i, r in enumerate(("FL", "FR", "SL", "SR"))}
        silent = np.zeros((960, 4), dtype=np.float32)
        assert b.schedule_test("SL") and not b.schedule_test("NOPE")
        for _ in range(60):                                       # 1.2 s of audio
            await push(b, silent)
        energy = {r: sum(float(np.abs(decode(p)[2]).sum()) for p in rec.audio()) for r, rec in recs.items()}
        assert energy["SL"] > 1e5
        assert energy["FL"] == energy["FR"] == energy["SR"] == 0
    run(go())


def test_test_all_plays_four_channels_in_order():
    async def go():
        b = make()
        b.set_source(4)
        recs = {r: (await connect(b, f"10.0.6.{i}", r))[0] for i, r in enumerate(("FL", "FR", "SL", "SR"))}
        assert b.schedule_test("ALL")
        silent = np.zeros((960, 4), dtype=np.float32)
        for _ in range(250):                                      # 5 s
            await push(b, silent)
        first = {}
        for r, rec in recs.items():
            for pkt in rec.audio():
                f, _, d = decode(pkt)
                if d.any():
                    first[r] = f
                    break
        assert set(first) == {"FL", "FR", "SL", "SR"}
        assert first["FL"] < first["FR"] < first["SR"] < first["SL"]     # clockwise: FL, FR, SR, SL
    run(go())


# ----------------------------------------------------------------------------- auto buffer
def test_auto_buffer_raises_only_after_repeated_glitches():
    async def go():
        b = make()
        a, _ = await connect(b, "10.0.7.1", "FL")
        c, _ = await connect(b, "10.0.7.2", "REAR")
        for p in b.clients:
            p.joined -= srv.JOIN_GRACE_S                                         # past their warm-up
        a.say(type="stats", rtt=3, ahead=300, glitches=0, state="播放中")
        await asyncio.sleep(0.02)
        assert not await b.auto_buffer_tick(time.monotonic())
        a.say(type="stats", rtt=3, ahead=300, glitches=2, state="播放中")        # 2 glitches: not enough
        await asyncio.sleep(0.02)
        assert not await b.auto_buffer_tick(time.monotonic())
        c.say(type="stats", rtt=3, ahead=300, glitches=1, state="缓冲中…")       # baseline
        c.say(type="stats", rtt=3, ahead=300, glitches=3, state="缓冲中…")       # +2 -> total 4 within window
        await asyncio.sleep(0.02)
        now = time.monotonic()
        assert await b.auto_buffer_tick(now)
        assert b.settings.delay_ms == 500 and b.auto_raises == 1 and "500" in b.auto_note
        assert a.msgs("config")[-1]["delay"] == 500 and c.msgs("config")[-1]["delay"] == 500
        a.say(type="stats", rtt=3, ahead=300, glitches=9, state="播放中")
        await asyncio.sleep(0.02)
        assert not await b.auto_buffer_tick(time.monotonic())                    # cooldown still active
        b.last_raise -= 20                                                       # ...until it has passed
        assert await b.auto_buffer_tick(time.monotonic())
        assert b.settings.delay_ms == 550
        b.settings.auto_buffer = False                                           # user turned auto off
        b.last_raise -= 20
        a.say(type="stats", rtt=3, ahead=300, glitches=20, state="播放中")
        await asyncio.sleep(0.02)
        assert not await b.auto_buffer_tick(time.monotonic())
        assert b.settings.delay_ms == 550
        b.settings.auto_buffer, b.settings.delay_ms = True, srv.DELAY_MAX        # already at the ceiling
        a.say(type="stats", rtt=3, ahead=300, glitches=40, state="播放中")
        await asyncio.sleep(0.02)
        assert not await b.auto_buffer_tick(time.monotonic())
        assert b.settings.delay_ms == srv.DELAY_MAX
    run(go())


def test_state_payload_shows_devices_and_levels():
    async def go():
        b = make()
        b.set_source(4)
        await connect(b, "10.0.8.1", "FL", device="iPhone")
        rear, _ = await connect(b, "10.0.8.2", "REAR", device="MatePad Pro 13.2")
        rear.say(type="stats", rtt=4.5, ahead=410, glitches=0, state="播放中")
        await push(b, const_block(4))
        st = b.state_payload()
        assert st["levels"]["SR"] == pytest.approx(0.4, abs=0.01) and st["levels"]["FL"] == pytest.approx(0.1, abs=0.01)
        labels = {d["role"]: d for d in st["devices"]}
        assert labels["REAR"]["label"] == "MatePad Pro 13.2" and labels["REAR"]["state"] == "播放中"
        assert labels["REAR"]["rtt"] == 4.5 and labels["FL"]["label"] == "iPhone"
        assert b.state_payload()["levels"]["SR"] == 0          # levels are peak-since-last-read
        assert st["source"]["format"] == "PCM 声道型 4.0" and st["source"]["atmos"] is False
    run(go())


# ----------------------------------------------------------------------------- calibration
def simulated_worker(bridge, latencies, common=0.037, seconds=12.0):
    """Stands in for the laptop microphone: hears each click `latency + common` seconds late."""
    def worker(present):
        click = sr.calibration_click()
        base = bridge.frame_cursor + int(0.8 * RATE)
        t0 = bridge.clock.ms_at(base) / 1000.0 - 0.8
        mic = np.random.default_rng(1).normal(0, 0.01, int(seconds * RATE))
        starts = []
        for k, ch in enumerate(present):
            start = base + int(k * 1.2 * RATE)
            starts.append(start)
            heard = bridge.clock.ms_at(start) / 1000.0 + (bridge.settings.delay_ms + bridge.settings.trim[ch]) / 1000.0
            at = int((heard + latencies[ch] + common - t0) * RATE)
            mic[at:at + len(click)] += click * 0.5
        return t0, starts, mic
    return worker


def test_calibration_aligns_all_channels():
    async def go():
        b = make()
        b.set_source(4)
        recs = {r: (await connect(b, f"10.0.9.{i}", r))[0] for i, r in enumerate(("FL", "FR", "REAR"))}
        for k in range(20):
            await push(b, const_block(4), 1000.0 + 20 * k)
        lat = {"FL": 0.020, "FR": 0.055, "SL": 0.090, "SR": 0.090}
        b.calibration_worker = simulated_worker(b, lat)
        await b.run_calibration()
        assert b.cal["status"] == "done", b.cal
        t = b.settings.trim
        totals = [lat[c] * 1000 + t[c] for c in lat]
        assert max(totals) - min(totals) < 2.0
        assert t["FL"] > t["FR"] > t["SL"] and t["SL"] == t["SR"]
        cfg = recs["REAR"].msgs("config")[-1]
        assert cfg["snap"] is True and cfg["trims"] == t
        # running it again changes (almost) nothing: it measures the residual after the trims
        before = dict(t)
        b.calibration_worker = simulated_worker(b, lat)
        await b.run_calibration()
        assert all(abs(b.settings.trim[c] - before[c]) <= 2 for c in lat)
    run(go())


def test_calibration_error_paths():
    async def go():
        b = make()
        b.set_source(4)
        await b.run_calibration()
        assert b.cal["status"] == "error" and "没有已连接" in b.cal["message"]
        await connect(b, "10.0.10.1", "FL")
        await connect(b, "10.0.10.2", "FR")
        await push(b, const_block(4))

        def silent_mic(present):
            return 0.0, [b.frame_cursor] * len(present), np.zeros(10 * RATE)
        b.calibration_worker = silent_mic
        await b.run_calibration()
        assert b.cal["status"] == "error" and "没有听到" in b.cal["message"]
        assert b.settings.trim == {r: 0 for r in sr.ALL_ROLES}   # FC included: a failed run touches nothing

        def no_mic(present):
            raise RuntimeError("找不到电脑麦克风。")
        b.calibration_worker = no_mic
        await b.run_calibration()
        assert b.cal["status"] == "error" and "麦克风" in b.cal["message"]
        assert not b.calibrating
    run(go())


def test_present_channels_expand_rear():
    async def go():
        b = make()
        await connect(b, "10.0.11.1", "FR")
        await connect(b, "10.0.11.2", "REAR")
        assert b.present_channels() == ["FR", "SL", "SR"]
    run(go())
