import time
from collections import Counter
from io import BytesIO
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

import music_tag
from loguru import logger
from mutagen import MutagenError
from mutagen.id3 import APIC, PictureType
from mutagen.mp3 import MP3
from PIL import Image, ImageOps
from yandex_music import Album, Client, Playlist, Track, TrackShort, TracksList
from yandex_music.exceptions import NetworkError, UnauthorizedError, YandexMusicError

DEFAULT_COVER_SIZE = "600x600"


def url_to_playlist(url_text: str, client: Client) -> Album | Playlist:
    url = urlparse(url_text)
    parts = url.path.strip("/").split("/")
    if url.hostname == "music.yandex.ru":
        match parts:
            case ["album", album_id] if album_id.isdigit():
                return client.albums_with_tracks(int(album_id))
            case ["users", user, "playlists", kind] if kind.isdigit():
                return client.users_playlists(int(kind), user)
    raise ValueError(f"Unsupported Yandex Music album or playlist URL: {url_text}")


def jpeg_cover(track: Track, size: str = DEFAULT_COVER_SIZE) -> bytes:
    data = track.download_cover_bytes(size=size)
    dimensions = tuple(map(int, size.split("x")))
    output = BytesIO()
    with Image.open(BytesIO(data)) as image:
        cover = ImageOps.fit(image.convert("RGB"), dimensions, method=Image.Resampling.LANCZOS)
        cover.save(output, format="JPEG", quality=80, optimize=True)
    return output.getvalue()


def replace_front_cover(path: Path, artwork: bytes) -> None:
    # Edit a local copy so a failed tag write cannot damage the original MP3.
    with TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp) / path.name
        copy2(path, pending)
        audio = MP3(pending)
        if audio.tags is None:
            audio.add_tags()
        tags = audio.tags
        version = 3 if tags.version[:2] == (2, 3) else 4
        if version == 3:
            tags.update_to_v23()
        description = "Front cover"
        for picture in tags.getall("APIC"):
            if picture.type == PictureType.COVER_FRONT:
                description = picture.desc
                del tags[picture.HashKey]
        # ID3 identifies pictures by description, including non-cover images.
        while f"APIC:{description}" in tags:
            description += " "
        tags.add(APIC(mime="image/jpeg", type=PictureType.COVER_FRONT,
                      desc=description, data=artwork))
        audio.save(v2_version=version)
        pending.replace(path)


class AlbumDownloader:
    def __init__(self, playlist: Playlist | Album | TracksList, out_folder=None,
                 bit_rate=192, codec="mp3", cover_size=DEFAULT_COVER_SIZE,
                 renew_album=False, existing_only=False):
        self.bit_rate = bit_rate
        self.codec = codec
        self.cover_size = cover_size
        self.renew_album = renew_album
        self.existing_only = existing_only

        if isinstance(playlist, Album):
            volumes = playlist.volumes or playlist.with_tracks().volumes
            self.tracks = [track for volume in volumes for track in volume]
            default_folder = str(playlist.id)
        elif isinstance(playlist, Playlist):
            self.tracks = playlist.tracks if playlist.tracks is not None else playlist.fetch_tracks()
            default_folder = str(playlist.kind)
        else:
            self.tracks = playlist.tracks
            default_folder = "my_likes"
        self.out_folder = Path(out_folder or default_folder).expanduser()

    def download_tracks(self) -> int:
        self.out_folder.mkdir(parents=True, exist_ok=True)
        results = Counter()
        for track in self.tracks:
            try:
                results[self.download_track(track)] += 1
            except UnauthorizedError:
                raise
            except (YandexMusicError, MutagenError, OSError, ValueError) as error:
                logger.error("Track {} failed: {}", track.id, error)
                results["failed"] += 1
        logger.info("Downloaded {}, refreshed covers {}, skipped {}, failed {}",
                    results["downloaded"], results["renewed"], results["skipped"], results["failed"])
        return results["failed"]

    def download_track(self, track: TrackShort | Track) -> str:
        path = self.out_folder / f"{track.id}.{self.codec}"
        legacy_path = self.out_folder / f"{track.track_id}.{self.codec}"
        existing = next((p for p in (path, legacy_path) if p.is_file()), None)
        if existing and not self.renew_album:
            return "skipped"
        if not existing and self.existing_only:
            return "skipped"

        for attempt in range(3):
            try:
                if isinstance(track, TrackShort):
                    track = track.fetch_track()
                if existing:
                    if not track.cover_uri:
                        logger.warning("No cover available for {}", existing.name)
                        return "skipped"
                    logger.info("Refreshing cover for {}", existing.name)
                    replace_front_cover(existing, jpeg_cover(track, self.cover_size))
                    return "renewed"

                logger.info("Downloading track {}", track.id)
                # Only expose the final filename once the audio and tags are complete.
                with TemporaryDirectory(dir=self.out_folder) as tmp:
                    pending = Path(tmp) / path.name
                    track.download(str(pending), self.codec, self.bit_rate)
                    self.write_metadata(pending, track, self.cover_size)
                    pending.replace(path)
                    return "downloaded"
            except NetworkError:
                if attempt == 2:
                    raise
                time.sleep(2)

    @staticmethod
    def write_metadata(path, track, cover_size=DEFAULT_COVER_SIZE):
        music_file = music_tag.load_file(str(path))
        if track.cover_uri:
            music_file["artwork"] = jpeg_cover(track, cover_size)
        music_file["title"] = track.title
        for artist in track.artists or []:
            music_file.append_tag("artist", artist["name"])
        music_file.save()
