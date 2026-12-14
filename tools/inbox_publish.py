#!/usr/bin/env python3
"""PrimeFeed backup publish: process story ZIPs dropped in inbox/."""
import json, os, re, sys, zipfile, datetime, shutil

ROOT = os.getcwd()
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
CATEGORIES = {'Agriculture','Business','Cricket & Sports','Crime & Law','Dharm-Astrology','Education','Entertainment','Government Schemes','Health','India','Lifestyle','Politics','Rozgar','Science','State & Local','Technology','Viral & Trending','Weather','World'}
RAW = 'https://raw.githubusercontent.com/dg3699613-bit/primefeed/main'

def now_ist():
    return datetime.datetime.now(IST).isoformat(timespec='seconds')

def load_json(path):
    with open(path, encoding='utf-8') as f: return json.load(f)

def save_compact(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))

def validate(story, feed_ids, files):
    errs = []
    sid = story.get('id','')
    if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', sid or ''): errs.append('id slug format galat hai')
    if sid in feed_ids: errs.append('duplicate id: ye khabar pehle se feed me hai')
    if story.get('category') not in CATEGORIES: errs.append('category 19 wali list me nahi hai: %r' % story.get('category'))
    for lang in ('hi','en'):
        d = story.get(lang) or {}
        for field in ('title','summary','body'):
            if not (d.get(field) or '').strip(): errs.append('%s.%s khaali hai' % (lang, field))
    hi_body = ((story.get('hi') or {}).get('body') or '').strip()
    en_body = ((story.get('en') or {}).get('body') or '').strip()
    if hi_body and not hi_body.splitlines()[-1].strip().startswith('फ़ोटो साभार:'):
        errs.append('Hindi body ki aakhiri line photo credit (फ़ोटो साभार:) nahi hai')
    if en_body and not en_body.splitlines()[-1].strip().startswith('Photo:'):
        errs.append('English body ki aakhiri line photo credit (Photo:) nahi hai')
    if 'photo.jpg' not in files: errs.append('photo.jpg ZIP me nahi hai')
    return errs

def main():
    inbox = os.path.join(ROOT, 'inbox')
    os.makedirs(inbox, exist_ok=True)
    zips = sorted(f for f in os.listdir(inbox) if f.lower().endswith('.zip'))
    results = []
    if not zips:
        print('inbox khaali hai'); return 0
    feed_path = os.path.join(ROOT, 'articles.json')
    feed = load_json(feed_path)
    articles = feed['articles']
    feed_ids = {a['id'] for a in articles}
    changed = False
    for zname in zips:
        zpath = os.path.join(inbox, zname)
        try:
            with zipfile.ZipFile(zpath) as z:
                names = {os.path.basename(n): n for n in z.namelist() if not n.endswith('/')}
                if 'story.json' not in names:
                    results.append((zname, False, 'story.json ZIP me nahi hai')); continue
                story = json.loads(z.read(names['story.json']).decode('utf-8'))
                errs = validate(story, feed_ids, names)
                # photo JPEG check
                if 'photo.jpg' in names:
                    head = z.read(names['photo.jpg'])[:3]
                    if head[:2] != b'\xff\xd8': errs.append('photo.jpg asli JPEG nahi hai')
                if errs:
                    results.append((zname, False, '; '.join(errs))); continue
                sid = story['id']
                # write photo + audio
                os.makedirs(os.path.join(ROOT,'images','articles'), exist_ok=True)
                os.makedirs(os.path.join(ROOT,'audio'), exist_ok=True)
                with open(os.path.join(ROOT,'images','articles',sid+'.jpg'),'wb') as f:
                    f.write(z.read(names['photo.jpg']))
                audio_hi = audio_en = None
                if 'audio-hi.mp3' in names:
                    with open(os.path.join(ROOT,'audio',sid+'-hi.mp3'),'wb') as f: f.write(z.read(names['audio-hi.mp3']))
                    audio_hi = '%s/audio/%s-hi.mp3' % (RAW, sid)
                if 'audio-en.mp3' in names:
                    with open(os.path.join(ROOT,'audio',sid+'-en.mp3'),'wb') as f: f.write(z.read(names['audio-en.mp3']))
                    audio_en = '%s/audio/%s-en.mp3' % (RAW, sid)
                ts = now_ist()
                article = {
                    'id': sid, 'category': story['category'], 'sub': story.get('sub',''),
                    'breaking': False, 'featured': False, 'trending': bool(story.get('trending', False)),
                    'publishedAt': ts, 'source': 'PrimeFeed Desk',
                    'image': '%s/images/articles/%s.jpg' % (RAW, sid),
                    'audioHi': audio_hi, 'audioEn': audio_en,
                    'hi': story['hi'], 'en': story['en'],
                }
                if story.get('district') and story.get('state'):
                    article['district'] = story['district']; article['state'] = story['state']
                articles.insert(0, article)
                feed_ids.add(sid); changed = True
                # body file
                os.makedirs(os.path.join(ROOT,'articles_body'), exist_ok=True)
                save_compact(os.path.join(ROOT,'articles_body',sid+'.json'),
                             {'id': sid, 'hi': {'body': story['hi']['body']}, 'en': {'body': story['en']['body']}})
                results.append((zname, True, 'publish ho gayi: %s (%s)' % (sid, ts)))
        except Exception as e:
            results.append((zname, False, 'error: %s' % e))
        finally:
            if os.path.exists(zpath): os.remove(zpath)
    if changed:
        feed['updatedAt'] = now_ist()
        save_compact(feed_path, feed)
        lite_articles = []
        for a in articles[:150]:
            b = {k: v for k, v in a.items()}
            b['hi'] = {k: v for k, v in a['hi'].items() if k != 'body'}
            b['en'] = {k: v for k, v in a['en'].items() if k != 'body'}
            lite_articles.append(b)
        save_compact(os.path.join(ROOT,'articles_lite.json'),
                     {'updatedAt': feed['updatedAt'], 'articles': lite_articles})
    lines = ['# PrimeFeed Inbox Result', '', 'Time: %s' % now_ist(), '']
    for zname, ok, msg in results:
        lines.append('- %s **%s** — %s' % ('✅' if ok else '❌', zname, msg))
    with open(os.path.join(inbox,'RESULT.md'),'w',encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    for zname, ok, msg in results: print(zname, ok, msg)
    return 0

if __name__ == '__main__':
    sys.exit(main())
