# Yandex Music Downloader

Download liked tracks, albums and playlists as MP3 files. New downloads default to
192 kbps with a **600×600 JPEG front cover at quality 80** when artwork is available.

## Install

Run these commands from the project root using Python 3.11 and Poetry.

```bash
poetry install --no-root
poetry run python -m ym_downloader --help
```

If you prefer pip, run the following commands and omit `poetry run` from the examples.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Sign in with a code

After installing or upgrading the dependencies, run this command from the project root.

```bash
poetry run python -m ym_downloader --login
```

1. Keep the terminal open. Open the Yandex verification URL it displays.
2. Enter the short code shown in the terminal and approve access on Yandex.
3. Wait for the confirmation. The downloader saves your access token privately
   in `.secrets.toml` and exits. You can now run a download command.

Run `--login` again to switch accounts or replace an expired token. If you cancel
with Ctrl+C or the code expires, your previous token stays in place. The command
uses the [Yandex Music client's OAuth device flow](https://ym.marshal.dev/token/).

### Using an existing token

You can also configure `.secrets.toml` manually.

```toml
[user]
token = "YOUR_YANDEX_MUSIC_TOKEN"
```

Keep this file private. The environment variable `DYNACONF_USER__TOKEN` takes
precedence over the saved token. Unset it to use the account from `--login`.

## Download only new tracks

Run this command to download your liked tracks. **Run it again with the same
output folder** whenever you add more likes.

```bash
poetry run python -m ym_downloader --likes -o ./my_likes
```

The first run in an empty folder downloads all your likes. Each later run reads
the current list and downloads only missing files. The same rule applies to
albums and playlists. No extra flag is needed.

- The downloader creates the folder if needed and saves tracks as `TRACK_ID.mp3`.
  It also checks the older `TRACK_ID:ALBUM_ID.mp3` filename.
- By default, existing files keep their current covers and bitrate. Removing a like leaves
  the local file in place. Renaming or moving a file makes it appear missing.
- Each run reports how many tracks were downloaded, skipped or failed.
  Rerun the same command to retry missing tracks after an interruption.

## Refresh album covers without downloading audio

Use the same folder and source as the original download. To update **only the
covers of existing MP3s** and skip missing tracks, run

```bash
poetry run python -m ym_downloader --likes -o ./my_likes --renew-album --existing-only
```

For each matching track ID, the downloader fetches the latest cover and replaces
the embedded front cover with a 600×600 JPEG at quality 80. It keeps the audio,
filename and other tags. If no cover is available or the update fails, the
original file stays intact. Only tracks still in the selected collection are checked.

Use `--renew-album` alone to refresh existing covers **and download new tracks**.
Both flags also work with album and playlist URLs. For example, to refresh a
playlist and add missing songs, run

```bash
poetry run python -m ym_downloader 'https://music.yandex.ru/users/USERNAME/playlists/123' -o ./playlist --renew-album
```

## Albums and playlists

Replace the example IDs and username with those from your Yandex Music URL.

```bash
poetry run python -m ym_downloader 'https://music.yandex.ru/album/12345' -o ./album
poetry run python -m ym_downloader 'https://music.yandex.ru/users/USERNAME/playlists/123' -o ./playlist
```

You can pass multiple URLs to one command. With `-o`, all tracks go to that folder.
Without `-o`, likes go to `my_likes`, albums to their album ID and playlists to
their playlist number.

Use `-bit 128`, `-bit 192` or `-bit 320` to request a bitrate available for the
track. Use `-cs 400x400` to request a smaller JPEG. To download a fresh set with
different settings while keeping the originals, choose a new output folder.
