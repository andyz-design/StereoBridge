"""Subwoofer (LFE) channel and the bilingual (Chinese / English) messages."""
import asyncio
import io
import re
import sys
from pathlib import Path

import numpy as np
import pytest

import server as srv
import surround as sr
from test_server_logic import connect, decode, make, push, run

RATE = sr.RATE


def tone(freq, n=RATE, amp=0.3, start=0):
    t = np.arange(start, start + n) / RATE
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def rms(x):
    x = np.asarray(x, dtype=np.float64)
    return float(np.sqrt(np.mean(x ** 2)))


# ----------------------------------------------------------------------------- surround: LFE core
def test_lfe_is_the_sixth_routed_column_with_its_own_packet():
    assert sr.ALL_ROLES == ("FL", "FR", "SL", "SR", "FC", "LFE") and sr.ALL_INDEX["LFE"] == 5
    block = np.tile(0.1 * np.arange(1, 7), (960, 1)).astype(np.float32)
    packets = sr.pack_roles(block, 0, 0.0)
    assert set(packets) == {"FL", "FR", "SL", "SR", "FC", "LFE", "REAR", "FRONT"}
    assert np.all(np.frombuffer(packets["LFE"][12:], dtype="<i2") == int(0.6 * 32767))


def test_lfe_channel_only_exists_in_5_1_and_7_1():
    for ch in (6, 8):
        frames = np.tile(0.1 * np.arange(1, ch + 1), (10, 1)).astype(np.float32)
        assert np.allclose(sr.lfe_channel(frames), 0.4)                 # column 3 = LFE
        assert sr.classify(ch).has_lfe and sr.classify(ch).to_dict()["lfe"] is True
    for ch in (1, 2, 4):
        frames = np.ones((10, ch), dtype=np.float32)
        assert not sr.lfe_channel(frames).any()                          # nothing is synthesised
        assert sr.classify(ch).to_dict()["lfe"] is False


def test_bass_management_averages_the_main_channels_without_the_lfe():
    stereo = np.column_stack([np.full(8, 0.4), np.full(8, 0.2)]).astype(np.float32)
    assert np.allclose(sr.main_bass(stereo), 0.3)
    six = np.tile([0.1, 0.2, 0.3, 0.9, 0.5, 0.6], (8, 1)).astype(np.float32)
    assert np.allclose(sr.main_bass(six), np.mean([0.1, 0.2, 0.3, 0.5, 0.6]))   # LFE (0.9) excluded
    r = sr.ChannelBedRenderer()
    assert np.allclose(r.sub(six, bass_redirect=False), 0.9)
    assert np.allclose(r.sub(six, bass_redirect=True), 0.9 + np.mean([0.1, 0.2, 0.3, 0.5, 0.6]))


def test_subwoofer_low_pass_is_linkwitz_riley_at_120_hz():
    def gain_db(freq):
        lp = sr.LowPass()
        x = tone(freq, RATE)
        y = np.concatenate([lp.process(x[i:i + 960]) for i in range(0, RATE, 960)])
        return 20 * np.log10(rms(y[RATE // 2:]) / rms(x[RATE // 2:]))
    assert gain_db(40) > -0.3                      # pass band
    assert abs(gain_db(120) - (-6.02)) < 0.3        # LR4: -6 dB at the crossover
    assert gain_db(480) < -45                       # 24 dB / octave
    assert gain_db(1500) < -80                      # calibration chirp range: gone


def test_low_pass_gives_the_same_result_for_any_block_size():
    rng = np.random.default_rng(3)
    x = rng.standard_normal(RATE // 2).astype(np.float32)
    whole = sr.LowPass().process(x)
    lp = sr.LowPass()
    parts, i = [], 0
    for size in (960, 17, 4096, 960, 1, 3000) * 10:
        if i >= len(x):
            break
        parts.append(lp.process(x[i:i + size]))
        i += size
    assert np.allclose(np.concatenate(parts), whole[:i], atol=1e-5)


def test_lfe_mix_option_is_not_applied_while_a_subwoofer_plays_it():
    r = sr.ChannelBedRenderer(lfe_mix=True)
    assert r.matrix(6)[3, 0] > 0 and r.matrix(6, split_lfe=True)[3, 0] == 0


# ----------------------------------------------------------------------------- server: LFE role
def test_subwoofer_device_gets_low_passed_lfe_and_mains_are_untouched():
    async def go():
        b = make()
        b.set_source(6)
        fl, _ = await connect(b, "10.40.0.1", "FL")
        sub, _ = await connect(b, "10.40.0.2", "LFE")
        assert sub.msgs("hello")[0]["role"] == "LFE" and b.lfe_active
        n = 960
        for k in range(50):                                   # 1 s: FL 1 kHz, LFE 50 Hz, everything else silent
            block = np.zeros((n, 6), dtype=np.float32)
            block[:, 0] = tone(1000, n, 0.3, k * n)
            block[:, 3] = tone(50, n, 0.3, k * n)
            await asyncio.to_thread(b.push_samples, block, 1000.0 + k * 20)
        await asyncio.sleep(0.1)
        s = np.concatenate([decode(p)[2] for p in sub.audio()]).astype(np.float64) / 32767
        f = np.concatenate([decode(p)[2] for p in fl.audio()]).astype(np.float64) / 32767
        half = len(s) // 2
        spec = np.abs(np.fft.rfft(s[half:] * np.hanning(len(s) - half)))
        peak_hz = np.argmax(spec) * RATE / (len(s) - half)
        assert abs(peak_hz - 50) < 3                          # the LFE...
        k1000 = int(round(1000 * (len(s) - half) / RATE))
        assert spec[k1000 - 3:k1000 + 4].max() < spec.max() * 1e-3   # ...plus the 1 kHz FL bass-managed, low-passed away
        gain = b.renderer.matrix(6, False, True)[0, 0]          # the usual 5.1 normalisation (centre fold)
        assert rms(f[half:]) == pytest.approx(0.3 * gain / np.sqrt(2), rel=0.02)  # FL: no LFE folded in
    run(go())


def test_without_a_subwoofer_the_lfe_column_is_silent_and_filter_idle():
    async def go():
        b = make()
        b.set_source(6)
        fl, _ = await connect(b, "10.41.0.1", "FL")
        assert not b.lfe_active
        await push(b, np.full((960, 6), 0.2, dtype=np.float32))
        assert float(b.levels[sr.ALL_INDEX["LFE"]]) == 0.0
        assert not b.sub_filter.tail.any()
    run(go())


def test_bass_redirect_setting_is_saved_and_broadcast(tmp_path):
    async def go():
        path = tmp_path / "s.json"
        b = make(settings_path=path)
        sub, _ = await connect(b, "10.42.0.1", "LFE")
        ctl, _ = await connect(b, "10.42.0.2", "CONTROL")
        assert sub.msgs("hello")[0]["config"]["bass"] is True
        ctl.say(type="set", bass=False)
        await asyncio.sleep(0.05)
        assert b.settings.bass_redirect is False and sub.msgs("config")[-1]["bass"] is False
        b.flush_save_now()
        assert srv.Settings(path).bass_redirect is False
        ctl.say(type="set", bass="yes")                       # untrusted junk is ignored
        await asyncio.sleep(0.05)
        assert b.settings.bass_redirect is False
    run(go())


def test_test_all_includes_the_subwoofer_with_a_low_tone():
    b = srv.StereoBridge("123456", True)
    b.lfe_active = True
    assert b.schedule_test("ALL")
    sub = [i for i in b.injections if i.col == sr.ALL_INDEX["LFE"]]
    assert len(sub) == 1 and len(b.injections) == 5
    spec = np.abs(np.fft.rfft(sub[0].samples))
    assert abs(np.argmax(spec) * RATE / len(sub[0].samples) - 80) < 2


def test_device_status_code_is_language_independent():
    async def go():
        b = make()
        dev, _ = await connect(b, "10.43.0.1", "LFE")
        dev.say(type="stats", rtt=2, ahead=300, glitches=0, state="Playing", code="playing")
        await asyncio.sleep(0.02)
        d = b.state_payload()["devices"][0]
        assert d["code"] == "playing" and d["state"] == "Playing"
        dev.say(type="stats", rtt=2, ahead=300, glitches=0, state="x", code="<script>")
        await asyncio.sleep(0.02)
        assert b.state_payload()["devices"][0]["code"] == ""
    run(go())


# ----------------------------------------------------------------------------- bilingual messages
def test_every_source_note_has_an_english_version():
    for ch in (1, 2, 3, 4, 6, 8):
        d = sr.classify(ch).to_dict()
        assert d["note"] and d["note_en"] and d["note"] != d["note_en"]
        assert not re.search(r"[一-鿿]", d["note_en"]), d["note_en"]
    assert sr.classify(2, "自定义", "custom").to_dict()["note_en"] == "custom"


def test_errors_auto_buffer_and_calibration_are_bilingual():
    async def go():
        b = make()
        bad, _ = await connect(b, "10.44.0.1", "FL", pin="000000")
        err = bad.msgs("error")[0]
        assert err["code"] == "pin" and "配对码" in err["message"] and "pairing code" in err["message_en"]
        await b.run_calibration()
        assert "没有已连接" in b.cal["message"] and b.cal["message_en"].startswith("No playback device")
        b.settings.auto_buffer = True
        b.clients.add(srv.Peer(None, "FL", asyncio.Queue()))
        b.glitch_events.extend([(0.0, 3)])
        b.last_raise = -100
        assert await b.auto_buffer_tick(now=1.0)
        auto = b.state_payload()["auto"]
        assert "提高到" in auto["note"] and auto["note_en"].startswith("Dropouts detected")
    run(go())


def test_console_language(monkeypatch):
    monkeypatch.setenv("STEREOBRIDGE_LANG", "en")
    assert srv.detect_lang() == "en"
    monkeypatch.setenv("STEREOBRIDGE_LANG", "zh")
    assert srv.detect_lang() == "zh"
    monkeypatch.setattr(srv, "CONSOLE_LANG", "en")
    assert srv.T("中", "en") == "en"
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    srv.print_join_qr("http://192.168.137.1:8765/#pin=123456")
    out = buf.getvalue()
    assert "Scan with a phone camera" in out or "This console cannot show" in out
    assert not re.search(r"[一-鿿]", out)


def test_every_chinese_text_in_the_page_has_an_english_twin():
    """The page's words live in client/src as tr('中文', 'English') pairs.  Any line with Chinese in it must be
    such a call (or say why not with an `i18n-ok` note), so nothing can be added in one language only."""
    src = Path(srv.__file__).parent / "client" / "src"
    files = sorted(src.rglob("*.ts")) + sorted(src.rglob("*.tsx"))
    assert len(files) > 10
    alone = []
    for f in files:
        for n, line in enumerate(f.read_text("utf-8").splitlines(), 1):
            if re.search(r"[一-鿿]", line) and "tr(" not in line and "i18n-ok" not in line:
                alone.append(f"{f.relative_to(src)}:{n}: {line.strip()[:60]}")
    assert not alone, "\n".join(alone)
    roles = (src / "engine" / "roles.ts").read_text("utf-8")
    assert "const ROLES = ['FL', 'FR', 'SL', 'SR', 'FC', 'LFE']" in roles
    assert "{role: 'LFE'," in (src / "room" / "PickStage.tsx").read_text("utf-8")     # the subwoofer can be picked
