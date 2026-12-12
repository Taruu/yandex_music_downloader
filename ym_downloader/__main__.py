if __package__:
    from .cli import run
else:
    from cli import run

raise SystemExit(run())
