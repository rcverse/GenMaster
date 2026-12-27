"""Human local status observation using the ordinary result page."""

import time

from rich.console import Group
from rich.live import Live

from genmaster.cli import page
from genmaster.cli.views import result_page


def watch_status(load_status) -> None:
    try:
        with Live(console=page.console(), screen=False, refresh_per_second=2) as live:
            while True:
                part = result_page(load_status(), title="Run status")
                room = page.width()
                lines = page.fitted(part.render(room, titled=False), room)
                live.update(Group(*lines), refresh=True)
                time.sleep(1)
    except KeyboardInterrupt:
        return
