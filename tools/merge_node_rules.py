#!/usr/bin/env python3
"""Добавить правила блока РФ в профиль xray ноды, не редактируя JSON руками.

Как пользоваться:
    python3 tools/merge_node_rules.py profile.json > candidate.json

profile.json   — профиль ноды целиком, как он есть в панели (Remnawave: Config Profiles).
candidate.json — тот же профиль с правилами блока РФ. Его проверяют командой xray run -test
                 и только потом вставляют обратно в панель.

Что делает скрипт:
  1. Ставит routing.domainStrategy = "IPIfNonMatch".
  2. Ставит пять правил из node/routing-node.json В НАЧАЛО routing.rules.
     Ваши правила остаются ниже, в прежнем порядке. Повторный запуск не задваивает правила.
  3. Добавляет outbound DIRECT (freedom) и BLOCK (blackhole), если их нет, а у DIRECT — правило
     finalRules, которое не пускает к локальным адресам ноды в момент подключения.
  4. Останавливается, если в профиле есть «финальное» правило на весь трафик
     (port 0-65535 или network tcp,udp): оно не даёт работать правилу geoip:ru.
     Чтобы скрипт удалил такое правило сам, добавьте ключ --remove-final-rule.

Сам профиль скрипт не меняет: результат печатается на экран, пояснения — в stderr.
Нужен только Python 3, без дополнительных пакетов.
"""
import argparse
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FRAGMENT = os.path.join(HERE, '..', 'node', 'routing-node.json')
SERVICE_KEYS = {'outboundTag', 'balancerTag', 'ruleTag', 'type', '_comment'}
ALL_PORTS = {'0-65535', '1-65535'}
ALL_NETWORKS = {'tcp,udp', 'udp,tcp'}


def say(msg):
    print(msg, file=sys.stderr)


def load(path, what):
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f)
    except FileNotFoundError:
        sys.exit(f'Ошибка: не найден файл {path} ({what}).')
    except json.JSONDecodeError as e:
        sys.exit(f'Ошибка: {path} — не JSON. Строка {e.lineno}, позиция {e.colno}: {e.msg}.\n'
                 f'Скорее всего, профиль скопирован не целиком: он должен начинаться с {{ и заканчиваться }}.')


def strip_comments(obj):
    if isinstance(obj, dict):
        return {k: strip_comments(v) for k, v in obj.items() if k != '_comment'}
    if isinstance(obj, list):
        return [strip_comments(v) for v in obj]
    return obj


def is_final_rule(rule):
    """Правило, которое совпадает с любым трафиком уже на первом проходе."""
    match = {k: v for k, v in rule.items() if k not in SERVICE_KEYS}
    if not match:
        return False
    for key, value in match.items():
        text = str(value).replace(' ', '')
        if key == 'port' and text in ALL_PORTS:
            continue
        if key == 'network' and text in ALL_NETWORKS:
            continue
        return False
    return True


def main():
    p = argparse.ArgumentParser(description='Добавить правила блока РФ в профиль xray ноды.')
    p.add_argument('profile', help='профиль ноды целиком (JSON из панели)')
    p.add_argument('fragment', nargs='?', default=DEFAULT_FRAGMENT,
                   help='файл с правилами (по умолчанию node/routing-node.json)')
    p.add_argument('--remove-final-rule', action='store_true',
                   help='удалить финальное правило port 0-65535 / network tcp,udp, если оно есть')
    args = p.parse_args()

    profile = load(args.profile, 'профиль ноды')
    fragment = strip_comments(load(args.fragment, 'правила блока РФ'))
    if not isinstance(profile, dict):
        sys.exit('Ошибка: профиль должен быть JSON-объектом { ... }.')

    routing = profile.setdefault('routing', {})
    old_strategy = routing.get('domainStrategy', 'AsIs (не задано)')
    routing['domainStrategy'] = 'IPIfNonMatch'
    if old_strategy != 'IPIfNonMatch':
        say(f'domainStrategy: {old_strategy} -> IPIfNonMatch')

    new_rules = fragment['routing']['rules']
    rules = routing.setdefault('rules', [])

    finals = [r for r in rules if is_final_rule(r)]
    if finals and not args.remove_final_rule:
        say('СТОП: в профиле есть финальное правило на весь трафик:')
        for r in finals:
            say('  ' + json.dumps(r, ensure_ascii=False))
        say('С ним правило geoip:ru не сработает для доменов (подробно — docs/01-client-routing.md, «Финальное правило»).')
        say('Удалите его из профиля сами или запустите скрипт ещё раз с ключом --remove-final-rule.')
        say('Без этого правила всё, что не попало в другие правила, уходит в ПЕРВЫЙ outbound.')
        sys.exit(2)
    for r in finals:
        say('Удалено финальное правило: ' + json.dumps(r, ensure_ascii=False))

    kept = [r for r in rules if r not in new_rules and r not in finals]
    repeated = len(rules) - len(kept) - len(finals)
    if repeated:
        say(f'Правила блока уже были в профиле ({repeated} шт.), поставлены заново в начало.')
    routing['rules'] = copy.deepcopy(new_rules) + kept
    say(f'Правил блока РФ в начале: {len(new_rules)}, ваших правил ниже: {len(kept)}.')

    outbounds = profile.setdefault('outbounds', [])
    by_tag = {o.get('tag'): o for o in outbounds if isinstance(o, dict)}
    frag_out = {o['tag']: o for o in fragment['outbounds']}

    direct = by_tag.get('DIRECT')
    if direct is None:
        outbounds.insert(0, copy.deepcopy(frag_out['DIRECT']))
        say('Добавлен outbound DIRECT (freedom) первым в списке.')
    elif direct.get('protocol') != 'freedom':
        sys.exit(f'Ошибка: outbound с тегом DIRECT есть, но это {direct.get("protocol")}, а не freedom. '
                 'Переименуйте его или поправьте теги в правилах.')
    else:
        # блок локальных адресов в момент подключения: в новых xray список называется firewall, в старых — finalRules
        settings = direct.setdefault('settings', {})
        key = 'firewall' if 'firewall' in settings else 'finalRules'
        own = settings.setdefault(key, [])
        for rule in frag_out['DIRECT']['settings']['finalRules']:
            if rule not in own:
                own.append(copy.deepcopy(rule))  # в конец: ваши правила allow, если есть, остаются выше
                say(f'У DIRECT добавлено правило {key}: блок локальных адресов (geoip:private) в момент подключения.')

    block = by_tag.get('BLOCK')
    if block is None:
        outbounds.append(copy.deepcopy(frag_out['BLOCK']))
        say('Добавлен outbound BLOCK (blackhole).')
    elif block.get('protocol') != 'blackhole':
        sys.exit(f'Ошибка: outbound с тегом BLOCK есть, но это {block.get("protocol")}, а не blackhole.')

    first = outbounds[0]
    if first.get('tag') != 'DIRECT':
        say(f'ВНИМАНИЕ: первый outbound — {first.get("tag")} ({first.get("protocol")}). '
            'Весь трафик, который не попал в правила, уходит в него. '
            'Если так и задумано, всё в порядке; обычно первым стоит DIRECT.')

    json.dump(profile, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write('\n')
    say('Готово. Дальше проверьте результат: docker exec -i remnanode xray run -test -c stdin: < candidate.json')


if __name__ == '__main__':
    main()
