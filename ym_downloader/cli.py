import argparse

from yandex_music.exceptions import UnauthorizedError, YandexMusicError

if __package__:
    from .config.loader import get_client, login
    from .utils import DEFAULT_COVER_SIZE, AlbumDownloader, url_to_playlist
else:
    from config.loader import get_client, login
    from utils import DEFAULT_COVER_SIZE, AlbumDownloader, url_to_playlist


def square_size(value):
    width, _, height = value.partition("x")
    if not width.isdecimal() or width != height or int(width) <= 0:
        raise argparse.ArgumentTypeError("Use a square size such as 600x600")
    return value


def run(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m ym_downloader",
        description="Download missing tracks from Yandex Music. Existing files are skipped by default.",
    )
    parser.add_argument("urls", metavar="URL", nargs="*", help="album or playlist URL")
    parser.add_argument("--login", "--get-token", action="store_true",
                        help="sign in with a Yandex device code and save the token to .secrets.toml")
    parser.add_argument("--likes", action="store_true", help="download your liked tracks")
    parser.add_argument("--renew-album", "--album-renew", action="store_true",
                        help="refresh front covers on existing MP3s and download missing tracks")
    parser.add_argument("--existing-only", action="store_true",
                        help="with --renew-album, skip missing tracks and download no audio")
    parser.add_argument("-o", "--out-path", "-out-path", help="destination folder")
    parser.add_argument("-cs", "--cover-size", "-cover-size", type=square_size,
                        default=DEFAULT_COVER_SIZE, help="JPEG dimensions (default 600x600)")
    parser.add_argument("-bit", "--bitrate", "-files_bitrate", type=int,
                        choices=[128, 192, 320], default=192, help="audio bitrate in kbps (default 192)")
    parser.add_argument("-ext", "--codec", "-file_extension", choices=["mp3", "aac", "acc"],
                        default="mp3", help="audio codec (default mp3)")
    args = parser.parse_args(argv)
    if args.login and (args.likes or args.urls or args.renew_album or args.existing_only):
        parser.error("Run --login separately from download commands.")
    if not args.login and not args.likes and not args.urls:
        parser.error("Provide an album or playlist URL, use --likes, or sign in with --login.")
    if args.existing_only and not args.renew_album:
        parser.error("--existing-only requires --renew-album.")
    if args.renew_album and args.codec != "mp3":
        parser.error("--renew-album requires MP3 files.")

    try:
        if args.login:
            login()
            return 0
        client = get_client()
        sources = [client.users_likes_tracks()] if args.likes else []
        sources.extend(url_to_playlist(url, client) for url in args.urls)
        failures = 0
        for source in sources:
            if source is None:
                parser.error("The requested collection is unavailable.")
            downloader = AlbumDownloader(source, args.out_path, bit_rate=args.bitrate,
                                         codec="aac" if args.codec == "acc" else args.codec,
                                         cover_size=args.cover_size, renew_album=args.renew_album,
                                         existing_only=args.existing_only)
            failures += downloader.download_tracks()
        return int(failures > 0)
    except UnauthorizedError:
        parser.error("Yandex Music rejected the token. Run --login again or check DYNACONF_USER__TOKEN.")
    except (ValueError, YandexMusicError, OSError) as error:
        parser.error(str(error))
    except KeyboardInterrupt:
        print("\nCancelled.")
        return 130


if __name__ == "__main__":
    raise SystemExit(run())
