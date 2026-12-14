"""Exact display geometry for preserved images; ratios always mean width:height."""
from math import gcd
import re

ORIENTATION_ZH = {'portrait': '竖版', 'landscape': '横版', 'square': '方形'}

def ratio_label(width, height):
    if width <= 0 or height <= 0:
        raise ValueError('Image dimensions must be positive')
    divisor = gcd(width, height)
    return f'{width // divisor}:{height // divisor}'

def canonical_ratio(value):
    value = str(value).strip().lower()
    aliases = {'竖版':'portrait','纵向':'portrait','横版':'landscape','横向':'landscape','方形':'square','正方形':'square','多比例':'mixed_aspect_ratios'}
    if value in aliases:
        return aliases[value]
    match = re.fullmatch(r'(?:aspect_ratio_|ratio_)?(\d+)\s*[:：/_]\s*(\d+)', value)
    if match:
        return ratio_label(int(match[1]), int(match[2]))
    return value

def measure_assets(named_paths):
    from PIL import Image

    geometry = []
    for name, path in named_paths:
        with Image.open(path) as image:
            width, height = image.size
            if image.getexif().get(274) in (5, 6, 7, 8):
                width, height = height, width
        geometry.append({'asset':name,'width':width,'height':height,
                         'aspect_ratio':ratio_label(width,height),
                         'orientation':'square' if width==height else 'landscape' if width>height else 'portrait'})
    ratios = list(dict.fromkeys(g['aspect_ratio'] for g in geometry))
    keywords = ['aspect_ratio_'+r.replace(':','_') for r in ratios]
    keywords += list(dict.fromkeys(g['orientation'] for g in geometry))
    if len(ratios)>1:
        keywords.append('mixed_aspect_ratios')
    return {'aspect_ratios':ratios,'aspect_ratio_keywords':keywords,'image_geometry':geometry}

def geometry_markdown(metadata):
    geometry = metadata.get('image_geometry', [])
    if not geometry:
        return ''
    lines = ['\n## Image aspect ratios\n',
             'Ratios are exact width:height after EXIF orientation; image bytes are unchanged.',
             'A multi-image template retains every page ratio. Shape does not determine design Type.\n',
             '- Aspect ratio keywords: '+', '.join('`'+k+'`' for k in metadata['aspect_ratio_keywords']),
             '\n| Reference asset | Display pixels | Width:height | Orientation |',
             '| --- | --- | --- | --- |']
    for g in geometry:
        lines.append(f"| {g['asset']} | {g['width']} × {g['height']} | {g['aspect_ratio']} | {g['orientation']} |")
    return '\n'.join(lines)+'\n'
