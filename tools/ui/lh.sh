#!/bin/sh
# lh.sh <étiquette> <nom> <chemin> [cookie]
set -e
tag=$1; n=$2; u=$3; ck=$4
H=""
[ -n "$ck" ] && H="--extra-headers={\"Cookie\":\"cp_session=$ck\"}"
CHROME_PATH=/usr/bin/google-chrome timeout 150 ${LIGHTHOUSE:-npx --yes lighthouse@12} "http://127.0.0.1:8777$u" --quiet --chrome-flags="--headless=new --no-sandbox" --only-categories=performance,accessibility,best-practices $H --output=json --output-path=/tmp/candipilot_lh_${tag}_$n.json >/dev/null 2>&1 || true
python3 -c "
import json;d=json.load(open('/tmp/candipilot_lh_${tag}_$n.json'));a=d['audits'];c=d['categories']
fails=[k for k,v in a.items() if v.get('score') is not None and v['score']<1 and v.get('scoreDisplayMode')=='binary' and k in [r['id'] for r in c['accessibility']['auditRefs']]]
print('$tag $n', {k:round(v['score']*100) for k,v in c.items()}, 'LCP',a['largest-contentful-paint']['displayValue'],'CLS',a['cumulative-layout-shift']['displayValue'],'TBT',a['total-blocking-time']['displayValue'], 'a11y KO:',fails)"
