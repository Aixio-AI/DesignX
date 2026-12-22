"""Verify matching template IDs against the complete sequence of reference images."""
from functools import lru_cache
from pathlib import Path, PurePosixPath
import stat
import zipfile

from clone.clone_records import HUB, is_official, parse_source
from iteration import is_relative_path, read_object, require
from portable_files import is_portable_path, portable_path_key
from preview_paths import bundle_path_matches
from push.package_files import staged_file, stream_hash
from push.push_package import BROWSE, browse_rows
from templates import TEMPLATE_ID, asset_sha256, matches


ARCHIVE = rf'items/[a-z0-9]+(?:-[a-z0-9]+)*/{TEMPLATE_ID}'


def verified_digest(item, metadata, open_reference):
    refs = metadata.get('reference_assets')
    require(metadata.get('id') == item, 'Template metadata has a different ID.')
    require(isinstance(refs, list) and refs and all(is_portable_path(ref) for ref in refs)
            and len(set(map(portable_path_key, refs))) == len(refs), 'Invalid ordered reference image list.')
    hashes = []
    for ref in refs:
        with open_reference(ref) as image:
            hashes.append(stream_hash(image))
    digest = asset_sha256(hashes)
    require(item == f'tpl-{digest[:20]}' and metadata.get('sha256') == digest
            and metadata.get('sha256_schema', 'designx-assets-v1') == 'designx-assets-v1',
            'The ordered image hashes disagree with the declared identity.')
    return digest


def local_digest(workspace, item, path):
    require(matches(path, ARCHIVE) and path.endswith('/' + item), 'Invalid template archive path.')
    metadata_path = staged_file(workspace, f'{path}/metadata.json', optional=True)
    if metadata_path is None:
        return None
    metadata = read_object(metadata_path.read_text(encoding='utf-8'))
    return verified_digest(item, metadata, lambda ref: staged_file(workspace, f'{path}/assets/{ref}').open('rb'))


def bundle_digest(bundle, item):
    with zipfile.ZipFile(bundle) as archive:
        files = set()
        seen = set()
        for member in archive.infolist():
            name = member.orig_filename.removesuffix('/') if member.is_dir() else member.orig_filename
            expected_type = stat.S_IFDIR if member.is_dir() else stat.S_IFREG
            require(is_portable_path(name) and portable_path_key(name) not in seen
                    and stat.S_IFMT(member.external_attr >> 16) in (0, expected_type),
                    'Invalid or duplicate bundle member.')
            seen.add(portable_path_key(name))
            if not member.is_dir():
                files.add(name)
        metadata_files = [name for name in files if name.endswith('/metadata.json')
                          and matches(name.rsplit('/', 1)[0], ARCHIVE)]
        require(len(metadata_files) == 1 and metadata_files[0].endswith(f'/{item}/metadata.json'),
                'Expected one metadata record for the requested template ID.')
        metadata_name = metadata_files[0]
        path = metadata_name.rsplit('/', 1)[0]
        require(all(name.startswith(path + '/') for name in files), 'Unrelated files in template bundle.')
        metadata = read_object(archive.read(metadata_name).decode('utf-8'))
        return verified_digest(item, metadata, lambda ref: archive.open(f'{path}/assets/{ref}'))


def catalog_source(origin):
    require(isinstance(origin, dict), 'Invalid template source.')
    repo = origin.get('repo_id')
    sha = origin.get('revision')
    path = origin.get('path')
    require(isinstance(repo, str) and parse_source(repo) == (repo, None, '')
            and matches(sha, r'[0-9a-f]{40}') and is_relative_path(path),
            'Template asset source must identify a pinned Dataset catalog.')
    return repo, sha, PurePosixPath(path).parent


def asset_witness(personal_snapshot, official_snapshot, official_origin, *, workspace=None, personal_origin=None):
    """Return a lazy comparison that downloads only the bundles involved in a conflict."""
    @lru_cache(maxsize=2)
    def catalog_metadata(snapshot):
        return read_object((snapshot / 'catalog.json').read_text(encoding='utf-8'))['_meta']

    @lru_cache(maxsize=2)
    def source_rows(repo, sha, folder):
        from huggingface_hub import hf_hub_download
        from huggingface_hub.errors import EntryNotFoundError

        try:
            index = hf_hub_download(repo, filename=str(folder / BROWSE), revision=sha,
                                    repo_type='dataset', endpoint=HUB)
        except EntryNotFoundError:
            return {}
        return browse_rows(Path(index))

    @lru_cache(maxsize=32)
    def downloaded_digest(item, repo, sha, name):
        from huggingface_hub import hf_hub_download
        from huggingface_hub.errors import EntryNotFoundError

        try:
            bundle = hf_hub_download(repo, filename=name, revision=sha, repo_type='dataset', endpoint=HUB)
        except EntryNotFoundError:
            return None
        return bundle_digest(Path(bundle), item)

    def remote_digest(item, snapshot, origin):
        meta = catalog_metadata(snapshot)
        overrides = meta.get('designx_item_sources', {})
        require(isinstance(overrides, dict), 'Invalid template source overrides.')
        if item in overrides:
            sources = [overrides[item]]
        else:
            sources = [source for source in (origin, meta.get('designx_source')) if source is not None]
        for source in sources:
            repo, sha, folder = catalog_source(source)
            name = f'bundles/{item}.zip'
            # Pinned official shard catalogs already identify their asset directory.
            # A personal package can itself be published under a subfolder.
            if not is_official(repo) or source['path'] == 'catalog.json':
                row = source_rows(repo, sha, folder).get(item)
                if row is not None:
                    name = row['download']
                    require(bundle_path_matches(name, item, legacy_shards=is_official(repo)),
                            'Invalid template bundle path in browse index.')
            digest = downloaded_digest(item, repo, sha, str(folder / name))
            if digest is not None:
                return digest
        raise ValueError('Reference images were unavailable at their pinned sources.')

    def same_asset(item, left, _right):
        try:
            require(matches(item, TEMPLATE_ID), 'Invalid template ID.')
            local = local_digest(Path(workspace), item, left[1]) if workspace is not None else None
            if local is None:
                local = remote_digest(item, personal_snapshot, personal_origin)
            upstream = remote_digest(item, official_snapshot, official_origin)
        except (ValueError, OSError, zipfile.BadZipFile, KeyError, RuntimeError) as error:
            raise ValueError(f'Could not verify images for matching template ID {item}: {error}') from error
        require(local == upstream, f'Conflicting full image hashes for matching template ID {item}.')
        return True

    return same_asset
