import json, sys
from collections import Counter
for t in sys.argv[1:]:
    d = json.load(open(f'work/gem/{t}.json', encoding='utf-8'))
    c = Counter(x.get('tool') for x in d['log'] if x.get('tool'))
    print(t, dict(c), '텍스트만', sum(1 for x in d['log'] if 'text' in x), '빈응답', sum(1 for x in d['log'] if x.get('empty')))
    a = json.load(open(f'work/r1_{t}/answer.json', encoding='utf-8'))
    print('  start', ' '.join(a['start_hand']), '| 끝', (a.get('end') or {}).get('how'))
    print('  ', ' / '.join(f"{x.get('draw') or (x.get('call') or {}).get('tile')}→{x.get('discard')}" for x in a['turns'][:12]))
