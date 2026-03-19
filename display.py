from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box
from models import Listing

console = Console()


SOURCE_COLORS = {
    "ImmobilienScout24": "bright_cyan",
    "Immowelt": "bright_green",
    "Kleinanzeigen": "bright_yellow",
}


def print_header(criteria: dict):
    listing_type = "KIRALIK" if criteria.get("type") == "rent" else "SATILIK"
    city = criteria.get("city", "?")
    price_range = f"{criteria.get('min_price', '?')} - {criteria.get('max_price', '?')} €"
    size_range = f"{criteria.get('min_size', '?')} - {criteria.get('max_size', '?')} m²"
    rooms_range = f"{criteria.get('min_rooms', '?')} - {criteria.get('max_rooms', '?')} oda"

    content = (
        f"[bold white]Tip:[/] [yellow]{listing_type}[/]   "
        f"[bold white]Şehir:[/] [cyan]{city}[/]   "
        f"[bold white]Fiyat:[/] [green]{price_range}[/]\n"
        f"[bold white]Büyüklük:[/] [magenta]{size_range}[/]   "
        f"[bold white]Odalar:[/] [blue]{rooms_range}[/]"
    )
    console.print(Panel(content, title="[bold]Arama Kriterleri[/]", border_style="bright_blue"))


def print_results(listings: list[Listing], show_description: bool = True, sort_by: str = "price"):
    if not listings:
        console.print("[red]Hiç ilan bulunamadı.[/]")
        return

    # Sort
    if sort_by == "price":
        listings.sort(key=lambda x: x.price if x.price else float("inf"))
    elif sort_by == "size":
        listings.sort(key=lambda x: x.size if x.size else 0, reverse=True)
    elif sort_by == "price_per_sqm":
        listings.sort(key=lambda x: x.price_per_sqm if x.price_per_sqm else float("inf"))

    # Stats
    prices = [l.price for l in listings if l.price]
    if prices:
        avg_price = sum(prices) / len(prices)
        console.print(
            f"\n[dim]Toplam [bold]{len(listings)}[/] ilan | "
            f"Ortalama fiyat: [bold]{avg_price:.0f} €[/] | "
            f"En ucuz: [bold]{min(prices):.0f} €[/] | "
            f"En pahalı: [bold]{max(prices):.0f} €[/][/dim]\n"
        )

    table = Table(
        box=box.ROUNDED,
        show_header=True,
        header_style="bold white on dark_blue",
        border_style="dim",
        expand=True,
        padding=(0, 1),
    )

    table.add_column("#", style="dim", width=3, justify="right")
    table.add_column("Kaynak", width=18)
    table.add_column("Başlık", min_width=20)
    table.add_column("Fiyat", justify="right", width=12)
    table.add_column("€/m²", justify="right", width=8)
    table.add_column("m²", justify="right", width=7)
    table.add_column("Oda", justify="right", width=5)
    table.add_column("Konum", min_width=15)

    for i, listing in enumerate(listings, 1):
        source_color = SOURCE_COLORS.get(listing.source, "white")
        price_str = f"{listing.price:.0f} {listing.price_unit}" if listing.price else "[dim]N/A[/]"
        ppsqm_str = f"{listing.price_per_sqm:.0f}" if listing.price_per_sqm else "[dim]-[/]"
        size_str = f"{listing.size:.0f}" if listing.size else "[dim]-[/]"
        rooms_str = f"{listing.rooms:.1f}".rstrip("0").rstrip(".") if listing.rooms else "[dim]-[/]"

        # Truncate title
        title = listing.title
        if len(title) > 45:
            title = title[:42] + "..."

        # Truncate address
        addr = listing.address
        if len(addr) > 25:
            addr = addr[:22] + "..."

        table.add_row(
            str(i),
            f"[{source_color}]{listing.source}[/]",
            title,
            f"[bold green]{price_str}[/]",
            ppsqm_str,
            size_str,
            rooms_str,
            f"[dim]{addr}[/]",
        )

    console.print(table)

    if show_description:
        console.print("\n[bold]Detaylar:[/]")
        for i, listing in enumerate(listings, 1):
            source_color = SOURCE_COLORS.get(listing.source, "white")
            price_str = f"{listing.price:.0f} {listing.price_unit}" if listing.price else "N/A"
            console.print(
                f"[dim]{i:2}.[/] [{source_color}]{listing.source}[/] | "
                f"[bold]{listing.title[:50]}[/] | "
                f"[green]{price_str}[/]"
            )
            console.print(f"    [link={listing.url}]{listing.url}[/link]")
            if listing.description:
                console.print(f"    [dim]{listing.description[:120]}...[/dim]")
            console.print()


def print_source_summary(source: str, count: int, error: str = None):
    color = SOURCE_COLORS.get(source, "white")
    if error:
        console.print(f"  [{color}]{source}[/]: [red]HATA - {error}[/]")
    else:
        console.print(f"  [{color}]{source}[/]: [bold]{count}[/] ilan bulundu")
