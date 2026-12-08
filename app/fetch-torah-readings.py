#!/usr/bin/env python3
"""Build offline weekday Torah readings from Hebcal CC BY 4.0 and public-domain Sefaria text.
No network calls on the device. A missing or malformed reading fails the build, rather than guessing verses.
"""
import datetime as dt
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).parent
BOOKS = {'Genesis':'Bereshit','Exodus':'Shemot','Leviticus':'Vaikrá','Numbers':'Bemidbar','Deuteronomy':'Devarim'}
VERSION = "Tanach with Ta'amei Hamikra"
COUNTS = {'Genesis':50,'Exodus':40,'Leviticus':27,'Numbers':36,'Deuteronomy':34}
LABELS = ['Cohén · כהן','Leví · לוי','Israel · ישראל','Cuarta Aliá · רביעי']

def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'HarHamoria/0.5.5 offline reading cache'}),timeout=45) as response:
                return json.load(response)
        except Exception:
            if attempt == 2: raise
            time.sleep(2**attempt)

def clean_verse(value):
    if not isinstance(value,str): raise ValueError('Invalid verse type')
    # Keep vocalization and cantillation; remove only presentation tags and section markers.
    value=html.unescape(re.sub(r'<[^>]+>','',value))
    value=re.sub(r'\s*\([פס]\)\s*',' ',value).strip()
    if not re.search('[\u05d0-\u05ea]',value): raise ValueError('Missing Hebrew verse')
    return html.escape(value)

def normalize_numbering(book, chapters):
    # Hebcal counts Numbers 25:19 separately; some WLC exports combine it
    # with 26:1. Preserve the source letters, vowels and cantillation.
    if book == 'Numbers' and len(chapters[24]) == 18:
        if len(chapters[25]) != 65:
            raise ValueError('Unexpected Numbers 26 length')
        first = chapters[25][0]
        match = re.match(r'^\s*(ו[\u0591-\u05bd\u05bf-\u05c7]*י[\u0591-\u05bd\u05bf-\u05c7]*ה[\u0591-\u05bd\u05bf-\u05c7]*י[\u0591-\u05bd\u05bf-\u05c7]*\s+[^\s]+\s+[^\s]+)(?:\s+(?:פ|\{פ\})\s+|\s+)(.+)$', first)
        def letters(text):
            return ''.join(re.findall('[א-ת]', text))
        if not match or letters(match[1]) != 'ויהיאחריהמגפה' or not letters(match[2]).startswith('ויאמריהוהאלמשה'):
            raise ValueError('Unrecognized merged Numbers 25:19 / 26:1: '+first)
        chapters[24].append(match[1])
        chapters[25][0] = match[2]
    return chapters

def load_book(book):
    url='https://storage.googleapis.com/sefaria-export/json/Tanakh/Torah/'+book+'/Hebrew/'+urllib.parse.quote(VERSION,safe='')+'.json'
    obj=fetch(url)
    if obj.get('versionTitle') != VERSION or obj.get('language') != 'he' or obj.get('license','').lower() not in ('public domain','public-domain'):
        raise ValueError('Unexpected text edition or license: '+book)
    chapters=obj['text']
    if not isinstance(chapters,list) or len(chapters)!=COUNTS[book] or any(not isinstance(c,list) or not c for c in chapters): raise ValueError('Incomplete book: '+book)
    return normalize_numbering(book, [[clean_verse(v) for v in c] for c in chapters])

def position(value):
    if not isinstance(value,str) or not re.fullmatch(r'[1-9]\d*:[1-9]\d*',value): raise ValueError('Invalid verse address: '+str(value))
    return tuple(map(int,value.split(':')))

def extract(books,part):
    book=part['k']; chapters=books[book]; b=position(part['b']); e=position(part['e'])
    if b>e or e[0]>len(chapters) or b[1]>len(chapters[b[0]-1]) or e[1]>len(chapters[e[0]-1]): raise ValueError('Invalid verse range: '+str(part))
    verses=[]
    for chapter in range(b[0],e[0]+1):
        verses.extend(chapters[chapter-1][b[1]-1 if chapter==b[0] else 0:e[1] if chapter==e[0] else None])
    if not verses or len(verses)!=part['v']: raise ValueError('Verse count mismatch: '+str(part))
    return ' '.join(verses)

def select(item):
    date=dt.date.fromisoformat(item['date'])
    if date.weekday()==5: return None # Shabbat prayers not yet supported by SiddurDynamic.
    name=item.get('name',{}).get('en','')
    if not isinstance(name,str): raise ValueError('Invalid reading name')
    # Only fill the placeholders supported by the weekday Siddur. Existing readings for
    # Chanukah, Rosh Chodesh, Purim and other fasts remain from Torat Emet.
    if name.startswith(('Pesach','Sukkot')) and ('Chol ha-Moed' in name or 'Chol HaMoed' in name or 'CH\u2019\u2019M' in name or "CH''M" in name or 'CH”M' in name or 'Hoshana' in name):
        return ('chol',item.get('fullkriyah'),4)
    if 'Tish' in name and 'Av' in name and 'Mincha' not in name and not name.startswith('Erev'):
        parts=item.get('fullkriyah')
        if isinstance(parts,dict) and 'M' in parts and parts.get('3')==parts['M']:
            parts={k:v for k,v in parts.items() if k!='M'}
        return ('tisha',parts,3)
    if date.weekday() in (0,3) and item.get('weekday') and not item.get('fullkriyah'):
        return ('ordinaryreading',item['weekday'],3)
    # Some API versions provide a weekday object alongside another reading; don't use it
    # on a festival. Recognize four-aliyah weekday festival readings by name and shape.
    if name.startswith(('Pesach','Sukkot','Hoshana')) and isinstance(item.get('fullkriyah'),dict) and set(item['fullkriyah'])=={'1','2','3','4'}:
        return ('chol',item['fullkriyah'],4)
    return None

def render(books,parts,count,before,after):
    if not isinstance(parts,dict) or set(parts)!=set(map(str,range(1,count+1))): raise ValueError('Unexpected aliyah keys: '+str(parts))
    out=[]
    for i in range(count):
        p=parts[str(i+1)]
        out.append('<p><big><b>'+LABELS[i]+'</b></big></p>')
        out.append('<p><small>'+html.escape(BOOKS[p['k']]+' '+p['b']+'–'+p['e'])+'</small></p>')
        out.extend('<p>'+s+'</p>' for s in before)
        out.append('<p>'+extract(books,p)+'</p>')
        out.append('<p>'+after+'</p>')
    return '\n'.join(out)

def import_items(items,books,before,after,result):
    for item in items:
        selected=select(item)
        if selected is None: continue
        kind,parts,count=selected
        date=item['date']
        key=date+'|'+kind
        if kind=='tisha' and (not isinstance(parts,dict) or [(parts.get(str(i),{}).get('k'),parts.get(str(i),{}).get('b'),parts.get(str(i),{}).get('e')) for i in range(1,4)]!=[('Deuteronomy','4:25','4:29'),('Deuteronomy','4:30','4:35'),('Deuteronomy','4:36','4:40')]):
            raise ValueError('Unexpected Tisha BeAv morning reading: '+date)
        value=render(books,parts,count,before,after)
        if key in result and result[key]!=value: raise ValueError('Conflicting readings: '+key)
        result[key]=value

def main():
    books={book:load_book(book) for book in BOOKS}
    source=json.loads((BASE/'siddur-source/Torat-Emet-357.json').read_text(encoding='utf8'))
    t=source['text']['Weekday Shacharit']['Torah Reading']
    before=[t[i] for i in [10,11,12,13,14,16]]; after=t[18]
    year=dt.date.today().year
    start=dt.date(year-2,1,1); end=dt.date(year+5,12,31); cursor=start; readings={}
    while cursor<=end:
        stop=min(cursor+dt.timedelta(days=179),end)
        params=urllib.parse.urlencode(dict(cfg='json',start=cursor.isoformat(),end=stop.isoformat(),i='off',triennial='off'))
        data=fetch('https://www.hebcal.com/leyning?'+params)
        if data.get('location')!='Diaspora' or data.get('range')!={'start':cursor.isoformat(),'end':stop.isoformat()} or not data.get('items'): raise ValueError('Unexpected Hebcal response: '+str(cursor))
        import_items(data['items'],books,before,after,readings)
        cursor=stop+dt.timedelta(days=1)
    counts={kind:sum(k.endswith('|'+kind) for k in readings) for kind in ('ordinaryreading','chol','tisha')}
    if counts['ordinaryreading']<600 or counts['chol']<40 or counts['tisha']<7: raise ValueError('Incomplete reading calendar: '+str(counts))
    for date,kind in [('2026-12-14','ordinaryreading'),('2026-12-17','ordinaryreading'),('2026-04-06','chol'),('2026-07-23','tisha'),('2026-10-02','chol')]:
        if start<=dt.date.fromisoformat(date)<=end and date+'|'+kind not in readings:
            raise ValueError('Missing reference date: '+date+' '+kind)
    result={'start':start.isoformat(),'end':end.isoformat(),'readings':readings,'credits':'Hebcal.com (CC BY 4.0); Sefaria / tanach.us, Tanach with Ta’amei Hamikra (Public Domain); Torat Emet 357 for blessings.'}
    out=BASE/'src/main/assets/siddur/torah-date-readings.json'
    temp=out.with_suffix('.tmp'); temp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf8');temp.replace(out)
    print('Offline readings:',counts,start,end)

if __name__=='__main__':main()
