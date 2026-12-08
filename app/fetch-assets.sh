#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p src/main/assets
base=https://raw.githubusercontent.com/google/fonts/main/ofl/davidlibre
for f in DavidLibre-Regular.ttf DavidLibre-Bold.ttf OFL.txt; do
  curl --retry 3 --fail --location "$base/$f" -o "src/main/assets/$f"
done
curl --retry 3 --fail --location -A 'HarHamoria Android build (community app)' 'https://upload.wikimedia.org/wikipedia/commons/a/a7/Challah_bread_on_a_pan.jpg' -o src/main/assets/challah.jpg
curl --retry 3 --fail --location -A 'HarHamoria Android build (community app)' 'https://upload.wikimedia.org/wikipedia/commons/4/42/Huevos_Haminados_shelled_and_unshelled.jpg' -o src/main/assets/egg.jpg
# Hebrew reader fonts (OFL). Discover actual filenames in the official directory.
python3 - <<'PY'
import json, os, urllib.request, pathlib
headers={'User-Agent':'HarHamoria-build','Accept':'application/vnd.github+json'}
if os.getenv('GH_TOKEN'): headers['Authorization']='Bearer '+os.environ['GH_TOKEN']
out=pathlib.Path('src/main/assets')
for folder,name in [('frankruhllibre','FrankRuhlLibre'),('notoserifhebrew','NotoSerifHebrew'),('notosanshebrew','NotoSansHebrew')]:
    url='https://api.github.com/repos/google/fonts/contents/ofl/'+folder
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=60) as r: files=json.load(r)
    fonts=[f for f in files if f['name'].endswith('.ttf') and 'Italic' not in f['name']]
    font=next((f for f in fonts if 'Regular' in f['name']),fonts[0])
    for item,dest in [(font,name+'.ttf'),(next(f for f in files if f['name']=='OFL.txt'),name+'-OFL.txt')]:
        with urllib.request.urlopen(item['download_url'],timeout=90) as r: payload=r.read()
        if dest.endswith('.ttf') and payload[:4] not in (b'\x00\x01\x00\x00',b'OTTO',b'ttcf'): raise ValueError('Invalid font '+dest)
        (out/dest).write_bytes(payload)
PY
