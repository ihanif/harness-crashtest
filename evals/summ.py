import json,sys,collections
d=json.load(open(sys.argv[1]))
print('cost',round(d.get('costUsd',0),2),'dur',d.get('durationSeconds'),'partial',d.get('partial'))
for c in d['cases']:
    runs=c['arms']['with']; tally=collections.defaultdict(list)
    print(c['name'],'score',round(c['aggregates']['score'],3),'errors',[r.get('error') for r in runs if r.get('error')])
    for r in runs:
        for g in r['graders']: tally[g['name']].append('P' if g['passed'] else 'F')
    for k,v in sorted(tally.items()): print('  ',k.ljust(20),''.join(v))
