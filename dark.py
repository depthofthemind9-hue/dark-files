import asyncio, base64, json, os, re, subprocess, sys, time
from datetime import date
import requests, edge_tts, arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.genai import types

KIND = sys.argv[1]
REEL = KIND == 'reel'
PRIVACY = os.environ.get('PRIVACY', 'private').strip().lower()
MODELS = ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.5-flash']
TOPICS = ['Dyatlov Pass incident', 'Mary Celeste', 'Flannan Isles Lighthouse', 'Somerton Man', 'D. B. Cooper',
          'Roanoke Colony', 'Dancing plague of 1518', 'Tunguska event', 'Hinterkaifeck murders', 'Voynich manuscript',
          'Oak Island mystery', 'Wow! signal', 'Princes in the Tower', 'Man in the Iron Mask', 'Kaspar Hauser',
          'Amelia Earhart', 'Antikythera mechanism', 'Ourang Medan', 'Poveglia', 'Hashima Island', 'Pripyat',
          'Winchester Mystery House', 'Catacombs of Paris', 'Aokigahara', 'Bloop', 'Taos Hum', 'Enfield poltergeist',
          'Borley Rectory', 'Amityville haunting', 'Mothman', 'Loch Ness Monster', 'Jack the Ripper', 'Zodiac Killer',
          'Isdal Woman', 'Lead Masks Case', 'Yuba County Five', 'Sodder children disappearance', 'Green children of Woolpit',
          "Devil's Footprints", 'Bermuda Triangle', 'Lost Army of Cambyses', 'Percy Fawcett', "Franklin's lost expedition",
          'Carroll A. Deering', 'Beast of Gévaudan', 'Count of St. Germain', 'Mad Gasser of Mattoon', 'Phaistos Disc',
          'Shugborough inscription', 'Beale ciphers', 'Toynbee tiles', 'Max Headroom signal hijacking', 'UVB-76',
          'Centralia mine fire', 'Door to Hell', 'Skeleton Lake', 'Roopkund', 'Flight 19', 'Philadelphia Experiment']
SYSTEM = ('You write for the Arabic YouTube channel Dark Files: horror, mystery and unexplained stories. '
          'Modern Standard Arabic, suspenseful cinematic storytelling, no headings, no stage directions. '
          'For true stories use only facts in the source, say clearly what is theory or legend, and accuse nobody. '
          'No gore, no graphic violence, no instructions for harm. Image prompts are in English.')
STYLE = 'Dark cinematic mystery atmosphere, moonlight and fog, film grain, no gore, no text, no letters. '


def ask(prompt, as_json=False):
    client = genai.Client(api_key=os.environ['GEMINI_API_KEY'])
    cfg = types.GenerateContentConfig(system_instruction=SYSTEM, temperature=0.8,
                                      response_mime_type='application/json' if as_json else 'text/plain')
    for model in MODELS:
        wait = 20
        for attempt in range(5):
            try:
                text = client.models.generate_content(model=model, contents=prompt, config=cfg).text
                if not as_json:
                    return text.strip()
                d = json.loads(text)
                return d[0] if isinstance(d, list) else d
            except Exception as e:
                print(model, str(e)[:120])
                if 'PerDay' in str(e) or 'NOT_FOUND' in str(e):
                    break
                time.sleep(wait)
                wait = min(wait * 2, 240)
    sys.exit('Gemini failed')


def wiki(title):
    r = requests.get('https://en.wikipedia.org/w/api.php', timeout=60,
                     headers={'User-Agent': 'DarkFilesBot/1.0 (personal YouTube channel)'},
                     params={'action': 'query', 'prop': 'extracts', 'explaintext': 1, 'redirects': 1,
                             'titles': title, 'format': 'json'})
    r.raise_for_status()
    text = list(r.json()['query']['pages'].values())[0].get('extract', '')
    if len(text) < 500:
        sys.exit('no Wikipedia article for ' + title)
    return text[:5000 if REEL else 18000]


def write():
    path = KIND + '/data.json'
    if os.path.exists(path):
        return json.load(open(path, encoding='utf-8'))
    days = max(0, (date.today() - date(2026, 12, 25)).days)
    true = not REEL or days % 2 == 0
    topic = TOPICS[::-1][(days // 2) % len(TOPICS)] if REEL else TOPICS[(days // 7) % len(TOPICS)]
    source = 'TRUE STORY. Topic: ' + topic + '\nSource:\n' + wiki(topic) if true else (
        'FICTION. Invent a new, original short horror story with invented people and places. Seed: ' + str(days))
    total = 1 if REEL else 6
    parts = []
    for i in range(total):
        size = '100 to 120 words, a strong hook first' if REEL else '350 to 450 words'
        text = ask(source + '\n\nWritten so far (end): ' + ' '.join(parts)[-1500:] + '\n\nWrite only part '
                   + str(i + 1) + ' of ' + str(total) + ', ' + size + ', in Arabic. Do not repeat earlier parts.')
        parts.append(text)
        print('part', i + 1, len(text.split()), 'words')
    script = '\n\n'.join(parts)
    count = 5 if REEL else 18
    for attempt in range(3):
        d = ask('Script:\n' + script + '\n\nReturn JSON with keys: title (Arabic, under 70 characters), description '
                '(Arabic, 80 words), tags (12 keywords), hashtags (4), thumb_text (2 to 4 Arabic words), thumb_prompt '
                '(English), prompts (list of exactly ' + str(count) + ' English image descriptions in story order)', True)
        if d.get('title') and len(d.get('prompts') or []) >= 3:
            break
    else:
        sys.exit('bad package from Gemini')
    d['prompts'] = [str(p) for p in d['prompts']][:count]
    note = ('المصدر: ويكيبيديا (' + topic + ') CC BY-SA') if true else 'قصة خيالية.'
    d['description'] = str(d.get('description', '')) + '\n\n' + note + '\nأعد بمساعدة الذكاء الاصطناعي.'
    d['script'] = script if true else 'هذه قصة خيالية. ' + script
    json.dump(d, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    return d


def ffmpeg(*args):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error'] + list(args), check=True)


def concat_list(path, files):
    with open(path, 'w') as f:
        for p in files:
            f.write('file ' + chr(39) + os.path.abspath(p) + chr(39) + '\n')


async def speak(text, path):
    wait = 15
    for attempt in range(8):
        try:
            await edge_tts.Communicate(text, VOICE, rate='+5%' if REEL else '-5%').save(path + '.tmp')
            if os.path.getsize(path + '.tmp') > 1000:
                os.replace(path + '.tmp', path)
                return
        except Exception as e:
            print('voice retry', attempt + 1, str(e)[:60])
        await asyncio.sleep(wait)
        wait = min(wait * 2, 180)
    sys.exit('voice failed: ' + path)


VOICE = 'ar-EG-ShakirNeural'


def voice(script):
    out = KIND + '/voice.mp3'
    if os.path.exists(out):
        return out
    chunks, cur = [], ''
    for s in re.split(r'(?<=[.!?؟\n])\s+', script.strip()):
        if cur and len(cur) + len(s) > 800:
            chunks.append(cur)
            cur = s
        else:
            cur = (cur + ' ' + s).strip()
    chunks.append(cur)
    files = []
    for i, chunk in enumerate(chunks):
        p = KIND + '/a' + str(i).zfill(3) + '.mp3'
        if not os.path.exists(p):
            asyncio.run(speak(chunk, p))
            time.sleep(3)
        files.append(p)
    concat_list(KIND + '/audio.txt', files)
    ffmpeg('-f', 'concat', '-safe', '0', '-i', KIND + '/audio.txt', '-c', 'copy', out)
    return out


def picture(prompt, path):
    if os.path.exists(path):
        return path
    url = ('https://api.cloudflare.com/client/v4/accounts/' + os.environ['CLOUDFLARE_ACCOUNT_ID']
           + '/ai/run/@cf/black-forest-labs/flux-1-schnell')
    for attempt in range(6):
        r = requests.post(url, headers={'Authorization': 'Bearer ' + os.environ['CLOUDFLARE_API_TOKEN']},
                          json={'prompt': (STYLE + prompt)[:1900], 'steps': 4}, timeout=180)
        if r.status_code == 200:
            open(path, 'wb').write(base64.b64decode(r.json()['result']['image']))
            time.sleep(2)
            return path
        print('image', r.status_code, r.text[:150])
        if r.status_code in (401, 403) or 'daily free allocation' in r.text:
            break
        time.sleep(20)
    sys.exit('image failed')


def video(images, audio):
    out = KIND + '/final.mp4'
    if os.path.exists(out):
        return out
    total = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                           '-of', 'csv=p=0', audio]).decode())
    per = total / len(images) + 0.2
    size = '1080:1920' if REEL else '1920:1080'
    vf = ('split[a][b];[a]scale=' + size + ':force_original_aspect_ratio=increase,crop=' + size + ',boxblur=30:5[bg];'
          '[b]scale=1080:1080[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p')
    clips = []
    for i, im in enumerate(images):
        clip = KIND + '/c' + str(i).zfill(3) + '.mp4'
        ffmpeg('-loop', '1', '-framerate', '25', '-t', '%.2f' % per, '-i', im, '-vf', vf,
               '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', clip)
        clips.append(clip)
    concat_list(KIND + '/video.txt', clips)
    ffmpeg('-f', 'concat', '-safe', '0', '-i', KIND + '/video.txt', '-i', audio, '-map', '0:v', '-map', '1:a',
           '-c:v', 'copy', '-c:a', 'aac', '-b:a', '128k', '-shortest', KIND + '/tmp.mp4')
    os.replace(KIND + '/tmp.mp4', out)
    return out


def thumbnail(d):
    src = picture(str(d.get('thumb_prompt') or d['prompts'][0]), KIND + '/thumb_src.jpg')
    img = Image.open(src).convert('RGB').resize((1280, 1280)).crop((0, 280, 1280, 1000))
    shade = Image.new('L', (1280, 720), 0)
    ImageDraw.Draw(shade).rectangle((0, 430, 1280, 720), fill=170)
    img.paste((0, 0, 0), (0, 0), shade)
    draw = ImageDraw.Draw(img)
    text = get_display(arabic_reshaper.reshape(' '.join(str(d.get('thumb_text') or d['title']).split()[:4])))
    size = 170
    while True:
        font = ImageFont.truetype('/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf', size,
                                  layout_engine=ImageFont.Layout.BASIC)
        width = draw.textlength(text, font=font)
        if width <= 1180 or size <= 50:
            break
        size -= 8
    draw.text(((1280 - width) / 2, 660 - size * 1.3), text, font=font, fill=(255, 214, 0),
              stroke_width=8, stroke_fill=(0, 0, 0))
    img.save(KIND + '/thumb.jpg', quality=90)
    return KIND + '/thumb.jpg'


def upload(d, path, thumb):
    r = requests.post('https://oauth2.googleapis.com/token', timeout=60, data={
        'client_id': os.environ['YT_CLIENT_ID'].strip(), 'client_secret': os.environ['YT_CLIENT_SECRET'].strip(),
        'refresh_token': os.environ['YT_REFRESH_TOKEN'].strip(), 'grant_type': 'refresh_token'})
    if r.status_code != 200:
        sys.exit('token error ' + r.text[:300])
    auth = {'Authorization': 'Bearer ' + r.json()['access_token']}
    tags = [str(t).strip().lstrip('#') for t in (d.get('tags') or [])][:12]
    hashtags = ' '.join('#' + str(t).strip().lstrip('#').replace(' ', '_') for t in (d.get('hashtags') or []))
    title = str(d['title'])[:88] + (' #shorts' if REEL else '')
    desc = (d['description'] + '\n\n' + hashtags).encode('utf-8')[:4800].decode('utf-8', 'ignore')
    body = {'snippet': {'title': title, 'description': desc, 'tags': tags, 'categoryId': '24',
                        'defaultLanguage': 'ar', 'defaultAudioLanguage': 'ar'},
            'status': {'privacyStatus': PRIVACY, 'selfDeclaredMadeForKids': False}}
    size = os.path.getsize(path)
    start = requests.post('https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
                          headers=dict(auth, **{'Content-Type': 'application/json; charset=UTF-8',
                                                'X-Upload-Content-Type': 'video/mp4',
                                                'X-Upload-Content-Length': str(size)}),
                          data=json.dumps(body).encode('utf-8'), timeout=60)
    if start.status_code != 200:
        sys.exit('start error ' + start.text[:500])
    with open(path, 'rb') as f:
        up = requests.put(start.headers['Location'], data=f,
                          headers={'Content-Type': 'video/mp4', 'Content-Length': str(size)}, timeout=3600)
    if up.status_code not in (200, 201):
        sys.exit('upload error ' + up.text[:300])
    vid = up.json()['id']
    print('uploaded https://youtu.be/' + vid, 'as', PRIVACY)
    json.dump({'id': vid}, open(KIND + '/uploaded.json', 'w'))
    if thumb:
        t = requests.post('https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId=' + vid + '&uploadType=media',
                          headers=dict(auth, **{'Content-Type': 'image/jpeg'}), data=open(thumb, 'rb').read(), timeout=120)
        print('thumbnail', t.status_code, t.text[:200])


if __name__ == '__main__':
    os.makedirs(KIND, exist_ok=True)
    if os.path.exists(KIND + '/uploaded.json'):
        sys.exit(0)
    data = write()
    audio = voice(data['script'])
    images = [picture(p, KIND + '/i' + str(i).zfill(3) + '.jpg') for i, p in enumerate(data['prompts'])]
    movie = video(images, audio)
    upload(data, movie, None if REEL else thumbnail(data))
