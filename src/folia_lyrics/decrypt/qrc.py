from __future__ import annotations

from .common import inflate_deflate

# QQ QRC 解密 —— 逐字移植 folia 的 qrcDecrypt.ts（手写 3DES）。
# 注意：QQ 的"3DES"与标准 DES3 不等价（folia 用位置换手实现），
# 不能用 pycryptodome 的 DES3 替代；这里按 JS 原样移植并通过真实 hex 验证。

QRC_KEY = b"!@#)(*$%123ZXC!@!@#)(NHL"

SBOX: list[list[int]] = [
    [
        14, 4, 13, 1, 2, 15, 11, 8, 3, 10, 6, 12, 5, 9, 0, 7,
        0, 15, 7, 4, 14, 2, 13, 1, 10, 6, 12, 11, 9, 5, 3, 8,
        4, 1, 14, 8, 13, 6, 2, 11, 15, 12, 9, 7, 3, 10, 5, 0,
        15, 12, 8, 2, 4, 9, 1, 7, 5, 11, 3, 14, 10, 0, 6, 13,
    ],
    [
        15, 1, 8, 14, 6, 11, 3, 4, 9, 7, 2, 13, 12, 0, 5, 10,
        3, 13, 4, 7, 15, 2, 8, 15, 12, 0, 1, 10, 6, 9, 11, 5,
        0, 14, 7, 11, 10, 4, 13, 1, 5, 8, 12, 6, 9, 3, 2, 15,
        13, 8, 10, 1, 3, 15, 4, 2, 11, 6, 7, 12, 0, 5, 14, 9,
    ],
    [
        10, 0, 9, 14, 6, 3, 15, 5, 1, 13, 12, 7, 11, 4, 2, 8,
        13, 7, 0, 9, 3, 4, 6, 10, 2, 8, 5, 14, 12, 11, 15, 1,
        13, 6, 4, 9, 8, 15, 3, 0, 11, 1, 2, 12, 5, 10, 14, 7,
        1, 10, 13, 0, 6, 9, 8, 7, 4, 15, 14, 3, 11, 5, 2, 12,
    ],
    [
        7, 13, 14, 3, 0, 6, 9, 10, 1, 2, 8, 5, 11, 12, 4, 15,
        13, 8, 11, 5, 6, 15, 0, 3, 4, 7, 2, 12, 1, 10, 14, 9,
        10, 6, 9, 0, 12, 11, 7, 13, 15, 1, 3, 14, 5, 2, 8, 4,
        3, 15, 0, 6, 10, 10, 13, 8, 9, 4, 5, 11, 12, 7, 2, 14,
    ],
    [
        2, 12, 4, 1, 7, 10, 11, 6, 8, 5, 3, 15, 13, 0, 14, 9,
        14, 11, 2, 12, 4, 7, 13, 1, 5, 0, 15, 10, 3, 9, 8, 6,
        4, 2, 1, 11, 10, 13, 7, 8, 15, 9, 12, 5, 6, 3, 0, 14,
        11, 8, 12, 7, 1, 14, 2, 13, 6, 15, 0, 9, 10, 4, 5, 3,
    ],
    [
        12, 1, 10, 15, 9, 2, 6, 8, 0, 13, 3, 4, 14, 7, 5, 11,
        10, 15, 4, 2, 7, 12, 9, 5, 6, 1, 13, 14, 0, 11, 3, 8,
        9, 14, 15, 5, 2, 8, 12, 3, 7, 0, 4, 10, 1, 13, 11, 6,
        4, 3, 2, 12, 9, 5, 15, 10, 11, 14, 1, 7, 6, 0, 8, 13,
    ],
    [
        4, 11, 2, 14, 15, 0, 8, 13, 3, 12, 9, 7, 5, 10, 6, 1,
        13, 0, 11, 7, 4, 9, 1, 10, 14, 3, 5, 12, 2, 15, 8, 6,
        1, 4, 11, 13, 12, 3, 7, 14, 10, 15, 6, 8, 0, 5, 9, 2,
        6, 11, 13, 8, 1, 4, 10, 7, 9, 5, 0, 15, 14, 2, 3, 12,
    ],
    [
        13, 2, 8, 4, 6, 15, 11, 1, 10, 9, 3, 14, 5, 0, 12, 7,
        1, 15, 13, 8, 10, 3, 7, 4, 12, 5, 6, 11, 0, 14, 9, 2,
        7, 11, 4, 1, 9, 12, 14, 2, 0, 6, 10, 13, 15, 3, 5, 8,
        2, 1, 14, 7, 4, 10, 8, 13, 15, 12, 9, 0, 3, 5, 6, 11,
    ],
]

KEY_RND_SHIFT = [1, 1, 2, 2, 2, 2, 2, 2, 1, 2, 2, 2, 2, 2, 2, 1]
KEY_PERM_C = [56, 48, 40, 32, 24, 16, 8, 0, 57, 49, 41, 33, 25, 17, 9, 1, 58, 50, 42, 34, 26, 18, 10, 2, 59, 51, 43, 35]
KEY_PERM_D = [62, 54, 46, 38, 30, 22, 14, 6, 61, 53, 45, 37, 29, 21, 13, 5, 60, 52, 44, 36, 28, 20, 12, 4, 27, 19, 11, 3]
KEY_COMPRESSION = [
    13, 16, 10, 23, 0, 4, 2, 27, 14, 5, 20, 9, 22, 18, 11, 3, 25, 7, 15, 6, 26, 19, 12, 1,
    40, 51, 30, 36, 46, 54, 29, 39, 50, 44, 32, 47, 43, 48, 38, 55, 33, 52, 45, 41, 49, 35, 28, 31,
]

_M32 = 0xFFFFFFFF


def _bitnum(a: bytes, b: int, c: int) -> int:
    index = (b // 32) * 4 + 3 - (b % 32) // 8
    shift = 7 - (b % 8)
    return ((a[index] >> shift) & 1) << c


def _bitnum_intr(a: int, b: int, c: int) -> int:
    return ((a >> (31 - b)) & 1) << c


def _bitnum_intl(a: int, b: int, c: int) -> int:
    return (((a << b) & 0x80000000) >> c) & _M32


def _sbox_bit(a: int) -> int:
    return (a & 32) | ((a & 31) >> 1) | ((a & 1) << 4)


def _initial_permutation(input_data: bytes) -> tuple[int, int]:
    s0 = (
        _bitnum(input_data, 57, 31) | _bitnum(input_data, 49, 30) | _bitnum(input_data, 41, 29) | _bitnum(input_data, 33, 28)
        | _bitnum(input_data, 25, 27) | _bitnum(input_data, 17, 26) | _bitnum(input_data, 9, 25) | _bitnum(input_data, 1, 24)
        | _bitnum(input_data, 59, 23) | _bitnum(input_data, 51, 22) | _bitnum(input_data, 43, 21) | _bitnum(input_data, 35, 20)
        | _bitnum(input_data, 27, 19) | _bitnum(input_data, 19, 18) | _bitnum(input_data, 11, 17) | _bitnum(input_data, 3, 16)
        | _bitnum(input_data, 61, 15) | _bitnum(input_data, 53, 14) | _bitnum(input_data, 45, 13) | _bitnum(input_data, 37, 12)
        | _bitnum(input_data, 29, 11) | _bitnum(input_data, 21, 10) | _bitnum(input_data, 13, 9) | _bitnum(input_data, 5, 8)
        | _bitnum(input_data, 63, 7) | _bitnum(input_data, 55, 6) | _bitnum(input_data, 47, 5) | _bitnum(input_data, 39, 4)
        | _bitnum(input_data, 31, 3) | _bitnum(input_data, 23, 2) | _bitnum(input_data, 15, 1) | _bitnum(input_data, 7, 0)
    ) & _M32

    s1 = (
        _bitnum(input_data, 56, 31) | _bitnum(input_data, 48, 30) | _bitnum(input_data, 40, 29) | _bitnum(input_data, 32, 28)
        | _bitnum(input_data, 24, 27) | _bitnum(input_data, 16, 26) | _bitnum(input_data, 8, 25) | _bitnum(input_data, 0, 24)
        | _bitnum(input_data, 58, 23) | _bitnum(input_data, 50, 22) | _bitnum(input_data, 42, 21) | _bitnum(input_data, 34, 20)
        | _bitnum(input_data, 26, 19) | _bitnum(input_data, 18, 18) | _bitnum(input_data, 10, 17) | _bitnum(input_data, 2, 16)
        | _bitnum(input_data, 60, 15) | _bitnum(input_data, 52, 14) | _bitnum(input_data, 44, 13) | _bitnum(input_data, 36, 12)
        | _bitnum(input_data, 28, 11) | _bitnum(input_data, 20, 10) | _bitnum(input_data, 12, 9) | _bitnum(input_data, 4, 8)
        | _bitnum(input_data, 62, 7) | _bitnum(input_data, 54, 6) | _bitnum(input_data, 46, 5) | _bitnum(input_data, 38, 4)
        | _bitnum(input_data, 30, 3) | _bitnum(input_data, 22, 2) | _bitnum(input_data, 14, 1) | _bitnum(input_data, 6, 0)
    ) & _M32

    return s0, s1


def _inverse_permutation(s0: int, s1: int) -> bytes:
    data = bytearray(8)
    data[3] = (
        _bitnum_intr(s1, 7, 7) | _bitnum_intr(s0, 7, 6) | _bitnum_intr(s1, 15, 5)
        | _bitnum_intr(s0, 15, 4) | _bitnum_intr(s1, 23, 3) | _bitnum_intr(s0, 23, 2)
        | _bitnum_intr(s1, 31, 1) | _bitnum_intr(s0, 31, 0)
    )

    data[2] = (
        _bitnum_intr(s1, 6, 7) | _bitnum_intr(s0, 6, 6) | _bitnum_intr(s1, 14, 5)
        | _bitnum_intr(s0, 14, 4) | _bitnum_intr(s1, 22, 3) | _bitnum_intr(s0, 22, 2)
        | _bitnum_intr(s1, 30, 1) | _bitnum_intr(s0, 30, 0)
    )

    data[1] = (
        _bitnum_intr(s1, 5, 7) | _bitnum_intr(s0, 5, 6) | _bitnum_intr(s1, 13, 5)
        | _bitnum_intr(s0, 13, 4) | _bitnum_intr(s1, 21, 3) | _bitnum_intr(s0, 21, 2)
        | _bitnum_intr(s1, 29, 1) | _bitnum_intr(s0, 29, 0)
    )

    data[0] = (
        _bitnum_intr(s1, 4, 7) | _bitnum_intr(s0, 4, 6) | _bitnum_intr(s1, 12, 5)
        | _bitnum_intr(s0, 12, 4) | _bitnum_intr(s1, 20, 3) | _bitnum_intr(s0, 20, 2)
        | _bitnum_intr(s1, 28, 1) | _bitnum_intr(s0, 28, 0)
    )

    data[7] = (
        _bitnum_intr(s1, 3, 7) | _bitnum_intr(s0, 3, 6) | _bitnum_intr(s1, 11, 5)
        | _bitnum_intr(s0, 11, 4) | _bitnum_intr(s1, 19, 3) | _bitnum_intr(s0, 19, 2)
        | _bitnum_intr(s1, 27, 1) | _bitnum_intr(s0, 27, 0)
    )

    data[6] = (
        _bitnum_intr(s1, 2, 7) | _bitnum_intr(s0, 2, 6) | _bitnum_intr(s1, 10, 5)
        | _bitnum_intr(s0, 10, 4) | _bitnum_intr(s1, 18, 3) | _bitnum_intr(s0, 18, 2)
        | _bitnum_intr(s1, 26, 1) | _bitnum_intr(s0, 26, 0)
    )

    data[5] = (
        _bitnum_intr(s1, 1, 7) | _bitnum_intr(s0, 1, 6) | _bitnum_intr(s1, 9, 5)
        | _bitnum_intr(s0, 9, 4) | _bitnum_intr(s1, 17, 3) | _bitnum_intr(s0, 17, 2)
        | _bitnum_intr(s1, 25, 1) | _bitnum_intr(s0, 25, 0)
    )

    data[4] = (
        _bitnum_intr(s1, 0, 7) | _bitnum_intr(s0, 0, 6) | _bitnum_intr(s1, 8, 5)
        | _bitnum_intr(s0, 8, 4) | _bitnum_intr(s1, 16, 3) | _bitnum_intr(s0, 16, 2)
        | _bitnum_intr(s1, 24, 1) | _bitnum_intr(s0, 24, 0)
    )
    return bytes(data)


def _f(state: int, key: list[int]) -> int:
    t1 = (
        _bitnum_intl(state, 31, 0)
        | ((state & 0xF0000000) >> 1)
        | _bitnum_intl(state, 4, 5)
        | _bitnum_intl(state, 3, 6)
        | ((state & 0x0F000000) >> 3)
        | _bitnum_intl(state, 8, 11)
        | _bitnum_intl(state, 7, 12)
        | ((state & 0x00F00000) >> 5)
        | _bitnum_intl(state, 12, 17)
        | _bitnum_intl(state, 11, 18)
        | ((state & 0x000F0000) >> 7)
        | _bitnum_intl(state, 16, 23)
    ) & _M32

    t2 = (
        _bitnum_intl(state, 15, 0)
        | ((state & 0x0000F000) << 15)
        | _bitnum_intl(state, 20, 5)
        | _bitnum_intl(state, 19, 6)
        | ((state & 0x00000F00) << 13)
        | _bitnum_intl(state, 24, 11)
        | _bitnum_intl(state, 23, 12)
        | ((state & 0x000000F0) << 11)
        | _bitnum_intl(state, 28, 17)
        | _bitnum_intl(state, 27, 18)
        | ((state & 0x0000000F) << 9)
        | _bitnum_intl(state, 0, 23)
    ) & _M32

    lrgstate = [
        (t1 >> 24) & 0xFF,
        (t1 >> 16) & 0xFF,
        (t1 >> 8) & 0xFF,
        (t2 >> 24) & 0xFF,
        (t2 >> 16) & 0xFF,
        (t2 >> 8) & 0xFF,
    ]

    xor_state = [item ^ key[idx] for idx, item in enumerate(lrgstate)]

    output_state = (
        (SBOX[0][_sbox_bit(xor_state[0] >> 2)] << 28)
        | (SBOX[1][_sbox_bit(((xor_state[0] & 0x03) << 4) | (xor_state[1] >> 4))] << 24)
        | (SBOX[2][_sbox_bit(((xor_state[1] & 0x0F) << 2) | (xor_state[2] >> 6))] << 20)
        | (SBOX[3][_sbox_bit(xor_state[2] & 0x3F)] << 16)
        | (SBOX[4][_sbox_bit(xor_state[3] >> 2)] << 12)
        | (SBOX[5][_sbox_bit(((xor_state[3] & 0x03) << 4) | (xor_state[4] >> 4))] << 8)
        | (SBOX[6][_sbox_bit(((xor_state[4] & 0x0F) << 2) | (xor_state[5] >> 6))] << 4)
        | SBOX[7][_sbox_bit(xor_state[5] & 0x3F)]
    ) & _M32

    return (
        _bitnum_intl(output_state, 15, 0) | _bitnum_intl(output_state, 6, 1) | _bitnum_intl(output_state, 19, 2)
        | _bitnum_intl(output_state, 20, 3) | _bitnum_intl(output_state, 28, 4) | _bitnum_intl(output_state, 11, 5)
        | _bitnum_intl(output_state, 27, 6) | _bitnum_intl(output_state, 16, 7) | _bitnum_intl(output_state, 0, 8)
        | _bitnum_intl(output_state, 14, 9) | _bitnum_intl(output_state, 22, 10) | _bitnum_intl(output_state, 25, 11)
        | _bitnum_intl(output_state, 4, 12) | _bitnum_intl(output_state, 17, 13) | _bitnum_intl(output_state, 30, 14)
        | _bitnum_intl(output_state, 9, 15) | _bitnum_intl(output_state, 1, 16) | _bitnum_intl(output_state, 7, 17)
        | _bitnum_intl(output_state, 23, 18) | _bitnum_intl(output_state, 13, 19) | _bitnum_intl(output_state, 31, 20)
        | _bitnum_intl(output_state, 26, 21) | _bitnum_intl(output_state, 2, 22) | _bitnum_intl(output_state, 8, 23)
        | _bitnum_intl(output_state, 18, 24) | _bitnum_intl(output_state, 12, 25) | _bitnum_intl(output_state, 29, 26)
        | _bitnum_intl(output_state, 5, 27) | _bitnum_intl(output_state, 21, 28) | _bitnum_intl(output_state, 10, 29)
        | _bitnum_intl(output_state, 3, 30) | _bitnum_intl(output_state, 24, 31)
    ) & _M32


def _crypt(input_data: bytes, key: list[list[int]]) -> bytes:
    s0, s1 = _initial_permutation(input_data)

    for idx in range(15):
        previous_s1 = s1
        s1 = (_f(s1, key[idx]) ^ s0) & _M32
        s0 = previous_s1
    s0 = (_f(s1, key[15]) ^ s0) & _M32

    return _inverse_permutation(s0, s1)


def _key_schedule(key: bytes, mode: int) -> list[list[int]]:
    schedule: list[list[int]] = [[0] * 6 for _ in range(16)]

    c = 0
    for i in range(28):
        c |= _bitnum(key, KEY_PERM_C[i], 31 - i)
    c &= _M32

    d = 0
    for i in range(28):
        d |= _bitnum(key, KEY_PERM_D[i], 31 - i)
    d &= _M32

    for i in range(16):
        s = KEY_RND_SHIFT[i]
        c = ((c << s) | (c >> (28 - s))) & 0xFFFFFFF0
        d = ((d << s) | (d >> (28 - s))) & 0xFFFFFFF0

        togen = 15 - i if mode == 0 else i

        for j in range(24):
            schedule[togen][j // 8] |= _bitnum_intr(c, KEY_COMPRESSION[j], 7 - (j % 8))
        for j in range(24, 48):
            schedule[togen][j // 8] |= _bitnum_intr(d, KEY_COMPRESSION[j] - 27, 7 - (j % 8))

    return schedule


def _tripledes_key_setup(key: bytes, mode: int) -> list[list[list[int]]]:
    key0 = key[0:8]
    key8 = key[8:16]
    key16 = key[16:24]

    if mode == 1:  # ENCRYPT
        return [_key_schedule(key0, 1), _key_schedule(key8, 0), _key_schedule(key16, 1)]
    # DECRYPT
    return [_key_schedule(key16, 0), _key_schedule(key8, 1), _key_schedule(key0, 0)]


def _tripledes_crypt(data: bytes, key_schedule: list[list[list[int]]]) -> bytes:
    temp = data
    for sub_schedule in key_schedule:
        temp = _crypt(temp, sub_schedule)
    return temp


def qrc_decrypt(encrypted_hex_or_bytes: str | bytes | bytearray) -> str:
    """QQ QRC 解密：hex→bytes，8 字节块 3DES-ECB 解密（末块零填充），再 inflate。"""
    if isinstance(encrypted_hex_or_bytes, str):
        hex_str = encrypted_hex_or_bytes.strip()
        encrypted = bytes.fromhex(hex_str)
    else:
        encrypted = bytes(encrypted_hex_or_bytes)

    if not encrypted:
        raise ValueError("No data to decrypt")

    schedule = _tripledes_key_setup(QRC_KEY, 0)  # 0 = DECRYPT

    decrypted = bytearray()
    for i in range(0, len(encrypted), 8):
        block = encrypted[i : min(i + 8, len(encrypted))]
        padded_block = block.ljust(8, b"\x00") if len(block) < 8 else block
        decrypted_block = _tripledes_crypt(padded_block, schedule)
        decrypted += decrypted_block[: len(block)]

    return inflate_deflate(bytes(decrypted))