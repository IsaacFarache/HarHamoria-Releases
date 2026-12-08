#!/usr/bin/env python3
"""Optional authenticated release publisher; no credentials in repository or APK."""
import hashlib,json,os,re,sys,pathlib,time
from urllib.parse import urljoin,urlsplit
import google.auth
from google.auth.transport.requests import AuthorizedSession
import requests
root=pathlib.Path.cwd(); repo='IsaacFarache/HarHamoria-Releases'; tag='v'+os.environ['VERSION_NAME']
creds,_=google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform']);session=AuthorizedSession(creds)
endpoint='https://firestore.googleapis.com/v1/projects/harhamoria-3143a/databases/(default)/documents/public/update'
manifest=json.loads((root/'dist/update-manifest.json').read_text());apk=root/'dist'/os.environ['APK_NAME'];manifest['url']=f'https://github.com/{repo}/releases/download/{tag}/{apk.name}'
assert manifest['sha256']==hashlib.sha256(apk.read_bytes()).hexdigest()
def public_download(url):
    allowed={'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com','github-releases.githubusercontent.com'}
    for _ in range(6):
        parsed=urlsplit(url)
        if parsed.scheme!='https' or parsed.hostname not in allowed or parsed.username or parsed.password or parsed.port not in (None,443):
            raise RuntimeError('Unsafe APK redirect')
        r=requests.get(url,stream=True,timeout=(15,60),allow_redirects=False)
        if r.status_code not in (301,302,303,307,308):return r
        location=r.headers.get('Location');r.close()
        if not location:raise RuntimeError('Missing redirect destination')
        url=urljoin(url,location)
    raise RuntimeError('Too many redirects')
def existing():
    resp=session.get(endpoint,timeout=30)
    if resp.status_code==404:return None
    resp.raise_for_status();doc=resp.json();version=int(doc['fields']['versionCode']['integerValue'])
    if version>=manifest['versionCode']:raise SystemExit('Refusing to publish an equal or older version.')
    return doc['updateTime']
if sys.argv[1]=='prepare':
    before=existing();(root/'dist/update-before.json').write_text(json.dumps(before))
elif sys.argv[1]=='commit':
    before=json.loads((root/'dist/update-before.json').read_text());digest=None
    for _ in range(5):
        try:
            with public_download(manifest['url']) as r:
                if r.status_code!=200:raise RuntimeError('APK not directly available')
                h=hashlib.sha256();total=0
                for chunk in r.iter_content(65536):
                    total+=len(chunk)
                    if total>100*1024*1024:raise RuntimeError('APK too large')
                    h.update(chunk)
                digest=h.hexdigest()
            if digest==manifest['sha256']:break
        except (requests.RequestException,RuntimeError):pass
        time.sleep(5)
    if digest!=manifest['sha256']:raise SystemExit('Public APK failed hash verification; Firestore not changed.')
    if existing()!=before:raise SystemExit('Release metadata changed concurrently; refusing overwrite.')
    fields={k:({'integerValue':str(v)} if isinstance(v,int) else {'stringValue':v}) for k,v in manifest.items()}
    params={'currentDocument.updateTime':before} if before else {'currentDocument.exists':'false'}
    resp=session.patch(endpoint,params=params,json={'fields':fields},timeout=30);resp.raise_for_status();print('Verified release published:',manifest['versionName'])
else:raise SystemExit('Use prepare or commit')
