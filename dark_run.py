import base64, os, time
from datetime import date, timedelta
import requests, arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps
import dark

START = date(2026, 12, 25)


class SlotDate(date):
    @classmethod
    def today(cls):
        days = max(0, (date.today() - START).days)
        if dark.REEL:
            days = days * 3 + min(2, max(0, (time.gmtime().tm_hour - 6) // 5))
        return START + timedelta(days=days)


real_ask = dark.ask


def ask(prompt, as_json=False):
    prompt = prompt.replace('2 to 4 Arabic words', '2 or 3 Arabic words that open a curiosity gap')
    prompt = prompt.replace('(Arabic, 80 words)', '(Arabic, 150 words, starts with two gripping lines)')
    return real_ask(prompt, as_json)


def thumbnail(d):
    prompt = ('YouTube thumbnail, one clear focal subject close up, eerie silhouette or mysterious object, '
              'red and blue rim light, strong contrast, ultra sharp, darker lower third. '
              + str(d.get('thumb_prompt') or d['prompts'][0]) + '. ' + dark.STYLE)[:1900]
    src = dark.KIND + '/thumb_src.jpg'
    url = ('https://api.cloudflare.com/client/v4/accounts/' + os.environ['CLOUDFLARE_ACCOUNT_ID']
           + '/ai/run/@cf/black-forest-labs/flux-2-klein-9b')
    r = requests.post(url, headers={'Authorization': 'Bearer ' + os.environ['CLOUDFLARE_API_TOKEN']}, timeout=240,
                      files={'prompt': (None, prompt), 'width': (None, '1280'), 'height': (None, '720')})
    if r.status_code == 200:
        open(src, 'wb').write(base64.b64decode(r.json()['result']['image']))
    else:
        print('thumb', r.status_code, r.text[:150])
        dark.picture(prompt, src)
    img = ImageOps.fit(Image.open(src).convert('RGB'), (1280, 720), Image.LANCZOS)
    img = ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(1.2)).enhance(1.2)
    grad = Image.new('L', (1, 720))
    for y in range(720):
        grad.putpixel((0, y), max(0, int(230 * (y - 270) / 450)))
    img.paste((0, 0, 0), (0, 0), grad.resize((1280, 720)))
    draw = ImageDraw.Draw(img)
    words = str(d.get('thumb_text') or d['title']).split()[:3]
    lines = [' '.join(words[:-1]), words[-1]] if len(words) > 1 else words
    lines = [get_display(arabic_reshaper.reshape(t)) for t in lines]
    size = 220
    while True:
        font = ImageFont.truetype('/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf', size,
                                  layout_engine=ImageFont.Layout.BASIC)
        if (all(draw.textlength(t, font=font) <= 1180 for t in lines) and size * 1.3 * len(lines) <= 450) or size <= 60:
            break
        size -= 8
    y = 700 - size * 1.3 * len(lines)
    for i, t in enumerate(lines):
        color = (235, 30, 30) if i == len(lines) - 1 else (255, 255, 255)
        draw.text(((1280 - draw.textlength(t, font=font)) / 2, y), t, font=font, fill=color,
                  stroke_width=10, stroke_fill=(0, 0, 0))
        y += size * 1.3
    img.save(dark.KIND + '/thumb.jpg', quality=93)
    return dark.KIND + '/thumb.jpg'


if __name__ == '__main__':
    dark.date = SlotDate
    dark.ask = ask
    os.makedirs(dark.KIND, exist_ok=True)
    if not os.path.exists(dark.KIND + '/uploaded.json'):
        data = dark.write()
        audio = dark.voice(data['script'])
        images = [dark.picture(p, dark.KIND + '/i' + str(i).zfill(3) + '.jpg') for i, p in enumerate(data['prompts'])]
        movie = dark.video(images, audio)
        dark.upload(data, movie, None if dark.REEL else thumbnail(data))
