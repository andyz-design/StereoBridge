"""Minimal QR Code encoder (byte mode, error-correction level M, versions 1-10).

Used to print a "scan to join" code in the console and to draw it in the control panel, so a phone
can open http://<pc>:<port>/#pin=123456 with its camera instead of typing an IP address and a PIN.
Pure Python, no dependencies.  The algorithm follows ISO/IEC 18004 (structure after Project Nayuki's
reference implementation, MIT licence).
"""
from __future__ import annotations

# Error-correction level M, indexed by version (index 0 unused).
_ECC_PER_BLOCK = (-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26)
_NUM_BLOCKS = (-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5)
_FORMAT_BITS_M = 0           # level M encodes as 00 in the format information
MAX_VERSION = 10


def _get_bit(x: int, i: int) -> bool:
    return (x >> i) & 1 != 0


def _raw_data_modules(ver: int) -> int:
    result = (16 * ver + 128) * ver + 64
    if ver >= 2:
        numalign = ver // 7 + 2
        result -= (25 * numalign - 10) * numalign - 55
        if ver >= 7:
            result -= 36
    return result


def _data_codewords(ver: int) -> int:
    return _raw_data_modules(ver) // 8 - _ECC_PER_BLOCK[ver] * _NUM_BLOCKS[ver]


def _gf_mul(x: int, y: int) -> int:
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_divisor(degree: int) -> list[int]:
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_mul(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_mul(root, 0x02)
    return result


def _rs_remainder(data: list[int], divisor: list[int]) -> list[int]:
    result = [0] * len(divisor)
    for b in data:
        factor = b ^ result.pop(0)
        result.append(0)
        for i, coef in enumerate(divisor):
            result[i] ^= _gf_mul(coef, factor)
    return result


class QrCode:
    """`modules[y][x]` is True for a dark module.  `size` = 17 + 4 * version."""

    def __init__(self, data: bytes, version: int | None = None, mask: int | None = None):
        ver = version or next((v for v in range(1, MAX_VERSION + 1)
                               if 4 + (8 if v < 10 else 16) + 8 * len(data) <= _data_codewords(v) * 8), None)
        if ver is None or not 1 <= ver <= MAX_VERSION:
            raise ValueError("text too long for a version 1-10 QR code")
        cap = _data_codewords(ver) * 8
        bits: list[int] = []

        def put(value: int, length: int) -> None:
            bits.extend((value >> i) & 1 for i in reversed(range(length)))

        put(0b0100, 4)                                   # byte mode
        put(len(data), 8 if ver < 10 else 16)
        for b in data:
            put(b, 8)
        if len(bits) > cap:
            raise ValueError("text too long for this version")
        put(0, min(4, cap - len(bits)))                  # terminator
        put(0, -len(bits) % 8)
        pad = 0xEC
        while len(bits) < cap:
            put(pad, 8)
            pad ^= 0xEC ^ 0x11
        codewords = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]

        self.version = ver
        self.size = ver * 4 + 17
        self.modules = [[False] * self.size for _ in range(self.size)]
        self._function = [[False] * self.size for _ in range(self.size)]
        self._draw_function_patterns()
        self._draw_codewords(self._add_ecc_and_interleave(codewords))
        if mask is None:
            best = None
            for m in range(8):
                self._apply_mask(m)
                self._draw_format_bits(m)
                score = self._penalty()
                if best is None or score < best[0]:
                    best = (score, m)
                self._apply_mask(m)                      # XOR again = undo
            mask = best[1]
        self.mask = mask
        self._apply_mask(mask)
        self._draw_format_bits(mask)
        del self._function

    # ---- function patterns ----
    def _set(self, x: int, y: int, dark: bool) -> None:
        self.modules[y][x] = dark
        self._function[y][x] = True

    def _draw_function_patterns(self) -> None:
        size = self.size
        for i in range(size):
            self._set(6, i, i % 2 == 0)
            self._set(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < size and 0 <= y < size:
                        self._set(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        pos = self._alignment_positions()
        last = len(pos) - 1
        for i, ax in enumerate(pos):
            for j, ay in enumerate(pos):
                if (i, j) in ((0, 0), (0, last), (last, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self._set(ax + dx, ay + dy, max(abs(dx), abs(dy)) != 1)
        self._draw_format_bits(0)                        # reserve the area; redrawn with the real mask
        if self.version >= 7:
            rem = self.version
            for _ in range(12):
                rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
            bits = self.version << 12 | rem
            for i in range(18):
                bit = _get_bit(bits, i)
                a, b = size - 11 + i % 3, i // 3
                self._set(a, b, bit)
                self._set(b, a, bit)

    def _alignment_positions(self) -> list[int]:
        if self.version == 1:
            return []
        numalign = self.version // 7 + 2
        step = (self.version * 8 + numalign * 3 + 5) // (numalign * 4 - 4) * 2
        result = [self.size - 7 - i * step for i in range(numalign - 1)] + [6]
        return list(reversed(result))

    def _draw_format_bits(self, mask: int) -> None:
        data = _FORMAT_BITS_M << 3 | mask
        rem = data
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = (data << 10 | rem) ^ 0x5412
        size = self.size
        for i in range(6):
            self._set(8, i, _get_bit(bits, i))
        self._set(8, 7, _get_bit(bits, 6))
        self._set(8, 8, _get_bit(bits, 7))
        self._set(7, 8, _get_bit(bits, 8))
        for i in range(9, 15):
            self._set(14 - i, 8, _get_bit(bits, i))
        for i in range(8):
            self._set(size - 1 - i, 8, _get_bit(bits, i))
        for i in range(8, 15):
            self._set(8, size - 15 + i, _get_bit(bits, i))
        self._set(8, size - 8, True)                     # the always-dark module

    # ---- data ----
    def _add_ecc_and_interleave(self, data: list[int]) -> list[int]:
        ver = self.version
        numblocks, ecclen = _NUM_BLOCKS[ver], _ECC_PER_BLOCK[ver]
        rawcodewords = _raw_data_modules(ver) // 8
        numshort = numblocks - rawcodewords % numblocks
        shortlen = rawcodewords // numblocks
        divisor = _rs_divisor(ecclen)
        blocks, k = [], 0
        for i in range(numblocks):
            dat = data[k:k + shortlen - ecclen + (0 if i < numshort else 1)]
            k += len(dat)
            ecc = _rs_remainder(dat, divisor)
            if i < numshort:
                dat = dat + [0]
            blocks.append(dat + ecc)
        out = []
        for i in range(len(blocks[0])):
            for j, blk in enumerate(blocks):
                if i != shortlen - ecclen or j >= numshort:
                    out.append(blk[i])
        return out

    def _draw_codewords(self, data: list[int]) -> None:
        size, i = self.size, 0
        right = size - 1
        while right >= 1:
            if right == 6:
                right = 5
            for vert in range(size):
                for j in range(2):
                    x = right - j
                    upward = ((right + 1) & 2) == 0
                    y = size - 1 - vert if upward else vert
                    if not self._function[y][x] and i < len(data) * 8:
                        self.modules[y][x] = _get_bit(data[i >> 3], 7 - (i & 7))
                        i += 1
            right -= 2

    def _apply_mask(self, mask: int) -> None:
        tests = (lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
                 lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
                 lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
                 lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0)
        test = tests[mask]
        for y in range(self.size):
            row, fn = self.modules[y], self._function[y]
            for x in range(self.size):
                if not fn[x] and test(x, y):
                    row[x] = not row[x]

    # ---- mask penalty (ISO 18004 rules N1-N4) ----
    def _penalty(self) -> int:
        size, m = self.size, self.modules
        result = 0

        def add_history(run: int, history: list[int]) -> None:
            if history[0] == 0:
                run += size
            history.pop()
            history.insert(0, run)

        def count_patterns(h: list[int]) -> int:
            n = h[1]
            core = n > 0 and h[2] == h[4] == h[5] == n and h[3] == n * 3
            return (1 if core and h[0] >= n * 4 and h[6] >= n else 0) + \
                   (1 if core and h[6] >= n * 4 and h[0] >= n else 0)

        def terminate(color: bool, run: int, history: list[int]) -> int:
            if color:
                add_history(run, history)
                run = 0
            add_history(run + size, history)
            return count_patterns(history)

        for line in [m[y] for y in range(size)] + [[m[y][x] for y in range(size)] for x in range(size)]:
            color, run, history = False, 0, [0] * 7
            for cell in line:
                if cell == color:
                    run += 1
                    if run == 5:
                        result += 3
                    elif run > 5:
                        result += 1
                else:
                    add_history(run, history)
                    if not color:
                        result += count_patterns(history) * 40
                    color, run = cell, 1
            result += terminate(color, run, history) * 40
        for y in range(size - 1):
            for x in range(size - 1):
                if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                    result += 3
        dark = sum(row.count(True) for row in m)
        total = size * size
        result += ((abs(dark * 20 - total * 10) + total - 1) // total - 1) * 10
        return result

    # ---- output ----
    def rows(self) -> list[str]:
        """Rows as '0'/'1' strings (1 = dark), without quiet zone."""
        return ["".join("1" if c else "0" for c in row) for row in self.modules]

    def terminal(self, border: int = 2) -> str:
        """Half-block rendering for a dark-background console: light modules are drawn, dark ones are
        left blank, two module rows per text line."""
        size = self.size + 2 * border

        def light(x: int, y: int) -> bool:
            x -= border
            y -= border
            return not (0 <= x < self.size and 0 <= y < self.size and self.modules[y][x])

        lines = []
        for y in range(0, size, 2):
            chars = []
            for x in range(size):
                top, bottom = light(x, y), (light(x, y + 1) if y + 1 < size else False)
                chars.append("█" if top and bottom else "▀" if top else "▄" if bottom else " ")
            lines.append("".join(chars))
        return "\n".join(lines)


def encode(text: str, **kw) -> QrCode:
    return QrCode(text.encode("utf-8"), **kw)
