import json, sys
a = json.load(open(sys.argv[1], encoding='utf-8'))
print('start', ' '.join(a['start_hand']), a.get('start_frame'))
for t in a['turns']:
    print(t['n'], t.get('draw'), t.get('call') or '', '->', t['discard'], '기리' if t.get('tsumogiri') else '', 'R' if t.get('riichi') else '', t.get('frames'), '?' if t.get('unsure') else '', (t.get('note') or '')[:100])
print(a['end']); print(a.get('unsure_notes'))
