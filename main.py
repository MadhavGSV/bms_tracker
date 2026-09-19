"""CLI entrypoint for BookMyShow Movie Show Monitor."""

from __future__ import annotations
import argparse
import asyncio
import logging
import signal
import sys

from config import Config
from monitor import BookMyShowMonitor


def setup_logging(verbose: bool = False):
    """Sets up formatted stdout logging."""
    level = logging.DEBUG if verbose else logging.INFO
    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.addHandler(handler)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="BookMyShow Movie Show Monitor for Hyderabad & Telegram Alerts"
    )
    parser.add_argument(
        "--movie",
        type=str,
        default=None,
        help="Movie title to monitor (default: The Paradise)"
    )
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="Direct BookMyShow movie or buytickets URL"
    )
    parser.add_argument(
        "--city",
        type=str,
        default=None,
        help="City name to monitor (default: hyderabad)"
    )
    parser.add_argument(
        "--dates",
        nargs="+",
        default=None,
        help="Dates to monitor (e.g. 2026-09-20 2026-09-21)"
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=None,
        help="Monitoring interval in seconds (default: 300, i.e. 5 minutes)"
    )
    parser.add_argument(
        "--mode",
        choices=["all", "favourites", "fav"],
        default=None,
        help="Theatre mode: 'all' or 'favourites'"
    )
    parser.add_argument(
        "--list-movies",
        action="store_true",
        help="List all movies currently available in the city and save to available_movies.json"
    )
    parser.add_argument(
        "--check-once",
        action="store_true",
        help="Run a single check cycle and exit"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print notifications to console instead of sending to Telegram"
    )
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Run browser in headed mode (shows browser window)"
    )
    parser.add_argument(
        "--web",
        action="store_true",
        default=True,
        help="Run web dashboard on http://localhost:8000 (default: True)"
    )
    parser.add_argument(
        "--no-web",
        dest="web",
        action="store_false",
        help="Disable web dashboard"
    )
    parser.add_argument(
        "--web-only",
        action="store_true",
        help="Run only the web dashboard without continuous background checks"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Web dashboard port (default: 8000)"
    )
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Web dashboard host (default: 0.0.0.0)"
    )
    parser.add_argument(
        "--formats",
        nargs="+",
        default=None,
        help="Screen format filters (e.g. --formats 'Dolby Atmos' 'PCX')"
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable detailed debug logging"
    )
    return parser.parse_args()


async def main_async():
    args = parse_args()
    setup_logging(verbose=args.verbose)

    config = Config.load()

    # Handle --list-movies
    if args.list_movies:
        from bms_client import BookMyShowClient
        city = args.city or config.city
        print(f"\n[BookMyShow] Scanning currently available movies in {city.title()}...\n")
        client = BookMyShowClient(city=city, headless=not args.headed)
        try:
            movies = await client.fetch_available_movies()
            print(f"{'#':<3} {'Movie Title':<32} {'Event ID':<12} {'Info':<35}")
            print("-" * 85)
            for idx, mv in enumerate(movies, 1):
                title = mv["title"][:30]
                ev_id = mv["event_id"]
                info = mv["info"][:34]
                print(f"{idx:<3} {title:<32} {ev_id:<12} {info:<35}")
            print("\nSaved full details with URLs to: available_movies.json\n")
            print("To monitor one of these movies, run:")
            print(f'  python main.py --movie "<Title>" --check-once --dry-run')
        finally:
            await client.close()
        return

    # CLI overrides
    if args.movie:
        config.movie_title = args.movie
    if args.url:
        config.movie_url = args.url
    if args.city:
        config.city = args.city
    if args.dates:
        config.monitored_dates = args.dates
    if args.interval:
        config.check_interval_seconds = args.interval
    if args.mode:
        config.theatre_mode = "favourites" if args.mode in ["favourites", "fav"] else "all"
    if args.formats:
        config.format_filters = args.formats
    if args.dry_run:
        config.telegram_bot_token = None
    if args.headed:
        config.headless = False

    monitor = BookMyShowMonitor(config)

    # Handle Ctrl+C / graceful shutdown
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, monitor.stop)
        except (NotImplementedError, AttributeError):
            # Windows signal handler fallback
            pass

    if args.check_once:
        print(f"\n[BookMyShow Monitor] Running single check cycle for '{config.movie_title}' in {config.city.title()}...\n")
        await monitor.initialize()
        changes = await monitor.run_check_cycle()
        await monitor.bms_client.close()
        print(f"\n[Completed] Single check finished. Changes detected: {len(changes)}")
        print(f"Human-readable shows summary exported to: current_shows.json\n")
    elif args.web_only:
        from web_server import create_app
        import uvicorn
        monitor.is_running = False
        app = create_app(monitor)
        server_cfg = uvicorn.Config(app, host=args.host, port=args.port, log_level="warning")
        server = uvicorn.Server(server_cfg)
        print(f"\n[BookMyShow Dashboard] Live at: http://localhost:{args.port}")
        print("Monitor loop is currently paused. Use dashboard buttons or Telegram to run checks.\n")
        await server.serve()
    else:
        print(f"\n[BookMyShow Monitor] Starting continuous monitoring for '{config.movie_title}' in {config.city.title()}...")
        print(f"Check interval: {config.check_interval_seconds}s (5 mins default)")
        print(f"Dates: {', '.join(config.monitored_dates)}")
        print(f"Theatre mode: {config.theatre_mode}")
        if config.format_filters:
            print(f"Format filters: {', '.join(config.format_filters)}")
        
        if args.web:
            from web_server import create_app
            import uvicorn
            app = create_app(monitor)
            server_cfg = uvicorn.Config(app, host=args.host, port=args.port, log_level="warning")
            server = uvicorn.Server(server_cfg)
            print(f"Web Dashboard live at: http://localhost:{args.port}\n")
            await asyncio.gather(monitor.start(), server.serve())
        else:
            print()
            await monitor.start()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\n[BookMyShow Monitor] Stopped by user.")


if __name__ == "__main__":
    main()
