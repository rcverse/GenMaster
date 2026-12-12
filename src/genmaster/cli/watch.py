"""Human local status observation using the ordinary result renderer."""

import time
from contextlib import redirect_stdout
from io import StringIO

from rich.console import Console
from rich.live import Live
from rich.text import Text

from genmaster.cli.views import render_result


def watch_status(load_status) -> None:
    console = Console()
    try:
        with Live(console=console, screen=False, refresh_per_second=2) as live:
            while True:
                value = load_status()
                with redirect_stdout(StringIO()) as capture:
                    render_result(value, title="GenMaster · Run Status")
                live.update(Text.from_ansi(capture.getvalue().rstrip("\n")), refresh=True)
                time.sleep(1)
    except KeyboardInterrupt:
        return
