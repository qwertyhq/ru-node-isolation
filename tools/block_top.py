#!/usr/bin/env python3
"""Что нода отправила в BLOCK и в DIRECT за последние N минут (access-лог xray).
Пример: python3 block_top.py /var/log/remnanode/access.log 30
Время в логе — локальное время ноды, скрипт сравнивает с локальным временем."""
import collections, datetime, re, sys

path = sys.argv[1]
minutes = int(sys.argv[2]) if len(sys.argv) > 2 else 30
since = (datetime.datetime.now() - datetime.timedelta(minutes=minutes)).strftime('%Y/%m/%d %H:%M:%S')
dest = re.compile(r'accepted \w+:([^ ]+):\d+ \[[^\]]*?(?:->|>>) ([^\]]+)\]')
top = {'BLOCK': collections.Counter(), 'DIRECT': collections.Counter()}
for line in open(path, errors='replace'):
    if line[:19] < since:
        continue
    m = dest.search(line)
    if not m or m.group(2) not in top:
        continue
    host = m.group(1)
    if not re.fullmatch(r'[\d.]+|[0-9a-fA-F:\[\]]+', host):
        host = '.'.join(host.split('.')[-2:])
    top[m.group(2)][host] += 1
for k, c in top.items():
    print(f'{k}: {sum(c.values())}  топ: {c.most_common(15)}')
