#!/usr/bin/env python3
"""Достать сети страны из geoip.dat (xray/v2ray) без зависимостей.
Пример: python3 extract_ru.py /tmp/node-geoip.dat > ru-node.txt
        python3 extract_ru.py geoip.dat CN      # другая страна
Несколько баз: прогнать каждую, склеить файлы — повторы схлопнет сборщик geoip."""
import sys, ipaddress


def varint(b, i):
    r = s = 0
    while True:
        x = b[i]; i += 1; r |= (x & 0x7f) << s; s += 7
        if x < 0x80:
            return r, i


def fields(b):
    i = 0
    while i < len(b):
        k, i = varint(b, i); f, t = k >> 3, k & 7
        if t == 2:
            n, i = varint(b, i); yield f, b[i:i + n]; i += n
        elif t == 0:
            v, i = varint(b, i); yield f, v
        else:
            raise ValueError(f'wire type {t}')


def nets(path, code):
    out = []
    for _, entry in fields(open(path, 'rb').read()):
        cc, cidrs = b'', []
        for f, v in fields(entry):
            if f == 1:
                cc = v
            elif f == 2:
                c = dict(fields(v)); cidrs.append((c[1], c.get(2, 0)))
        if cc.upper() == code:
            out += [ipaddress.ip_network((ipaddress.ip_address(ip), pl), strict=False) for ip, pl in cidrs]
    return out


if __name__ == '__main__':
    code = (sys.argv[2] if len(sys.argv) > 2 else 'RU').upper().encode()
    n = nets(sys.argv[1], code)
    for v in (4, 6):
        for x in ipaddress.collapse_addresses([y for y in n if y.version == v]):
            print(x)
