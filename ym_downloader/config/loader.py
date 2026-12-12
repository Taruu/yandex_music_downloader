import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import tomlkit
from dynaconf import Dynaconf
from tomlkit.exceptions import TOMLKitError
from yandex_music import Client, DeviceCode
from yandex_music.exceptions import DeviceAuthError, YandexMusicError

SECRETS = Path(".secrets.toml")


def get_client() -> Client:
    settings = Dynaconf(
        envvar_prefix="DYNACONF",
        settings_files=["settings.toml", str(SECRETS.resolve())],
    )
    token = settings.get("user.token")
    if not token:
        raise ValueError("Run python -m ym_downloader --login or set DYNACONF_USER__TOKEN.")
    return Client(token).init()


def show_code(code: DeviceCode) -> None:
    print(f"Open {code.verification_url} and enter {code.user_code} to approve sign-in.",
          flush=True)


def login() -> None:
    try:
        token = Client().device_auth(on_code=show_code)
    except DeviceAuthError:
        raise ValueError("Sign-in was not approved or the code expired. Retry with --login.") from None
    except YandexMusicError:
        raise ValueError("Could not sign in to Yandex. Check your connection and retry --login.") from None

    if not token.access_token:
        raise ValueError("Yandex did not return an access token. Retry with --login.")

    # Load after approval so edits made while waiting for the user are preserved.
    try:
        config = tomlkit.parse(SECRETS.read_text(encoding="utf-8")) if SECRETS.exists() else tomlkit.document()
    except (TOMLKitError, UnicodeError):
        raise ValueError("Invalid .secrets.toml. Fix the file and retry --login.") from None
    if "user" not in config:
        config["user"] = tomlkit.table()
    if not isinstance(config["user"], dict):
        raise ValueError("Expected a [user] table in .secrets.toml.")
    config["user"]["token"] = token.access_token

    # NamedTemporaryFile creates a private file (0600) on the same filesystem.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=SECRETS.parent, delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(tomlkit.dumps(config))
            tmp.close()
            pending.replace(SECRETS)
        finally:
            pending.unlink(missing_ok=True)
    print(f"Signed in. Saved the access token to {SECRETS}.")
    if "DYNACONF_USER__TOKEN" in os.environ:
        print("DYNACONF_USER__TOKEN overrides the saved token. Unset it to use this login.")
