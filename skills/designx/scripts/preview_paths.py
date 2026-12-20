"""Page order and WebP format shared by search and Dataset publication."""

import re


def asset_prefix(name):
    """Return only a safe shard prefix. Callers verify the complete asset name."""
    match = re.match(r'shards/[0-9a-f]+/', name) if isinstance(name, str) else None
    return match[0] if match else ''


def bundle_path_matches(name, item):
    return name == f'{asset_prefix(name)}bundles/{item}.zip'


def preview_path(item, page):
    return f'previews/{item}/{page:03d}.webp'


def row_preview_names(row, *, allow_shards=False):
    """List the files actually hosted by a browse row, including legacy covers."""
    item = row['id']
    if row['preview'] == f'previews/{item}.webp':
        return [row['preview']]
    prefix = asset_prefix(row['preview']) if allow_shards else ''
    if row['preview'] != prefix + preview_path(item, 1):
        raise ValueError(f'{item}: incorrect preview path.')
    return [prefix + preview_path(item, page) for page in range(1, row['pages'] + 1)]


def save_preview(image_path, preview):
    try:
        from PIL import Image, ImageOps
    except ImportError as error:
        raise ValueError('Install Pillow to generate DesignX WebP previews.') from error
    try:
        image = Image.open(image_path)
    except Image.DecompressionBombError as error:
        raise ValueError("Reference image exceeds Pillow's pixel safety limit.") from error
    with image:
        display = ImageOps.exif_transpose(image)
        width, height = display.size
        mode = 'RGBA' if 'A' in display.getbands() or 'transparency' in display.info else 'RGB'
        display = display.convert(mode)
        display.thumbnail((560, 420), Image.Resampling.LANCZOS)
        display.save(preview, format='WEBP', quality=85)
    return 'square' if width == height else 'landscape' if width > height else 'portrait'


def validate_preview(path):
    try:
        from PIL import Image
    except ImportError as error:
        raise ValueError('Install Pillow to validate the DesignX WebP previews.') from error
    try:
        preview = Image.open(path, formats=('WEBP',))
    except Image.DecompressionBombError as error:
        raise ValueError(f'{path.name}: oversized preview.') from error
    with preview:
        if preview.format != 'WEBP' or preview.width > 560 or preview.height > 420:
            raise ValueError(f'{path.name}: expected a WebP preview within 560 × 420.')
        preview.load()
