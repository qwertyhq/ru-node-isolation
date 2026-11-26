#!/usr/bin/env python3
"""Аудит исключений ноды: не переехал ли домен из ru-blocked-exceptions.txt на российский адрес.
Такой домен пройдёт мимо geoip-блока (правило DIRECT стоит выше) — его надо убрать из исключений.
Пример: python3 extract_ru.py geoip.dat > ru.txt
        python3 check_exceptions.py ../node/ru-blocked-exceptions.txt ru.txt
Резолвит системным DNS той машины, где запущен: запускать на ноде, а не в РФ."""
import ipaddress, socket, sys

domains = [l.split(':', 1)[-1].strip() for l in open(sys.argv[1]) if l.strip() and not l.startswith('#')]
nets = [ipaddress.ip_network(l.strip()) for l in open(sys.argv[2]) if l.strip()]
bad = 0
for d in domains:
    try:
        ips = {a[4][0] for a in socket.getaddrinfo(d, 443, proto=socket.IPPROTO_TCP)}
    except socket.gaierror as e:
        print(f'{d}: не резолвится ({e})'); continue
    ru = [ip for ip in ips if any(ipaddress.ip_address(ip) in n for n in nets)]
    print(f'{d}: {"РФ! " + ",".join(ru) if ru else "ok"}  ({", ".join(sorted(ips))})')
    bad += bool(ru)
sys.exit(1 if bad else 0)
