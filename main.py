#!/usr/bin/env python3
"""
Almanya Emlak İlan Toplayıcı
Desteklenen siteler: ImmobilienScout24, Immowelt, Kleinanzeigen
"""

import json
import sys
import argparse
from pathlib import Path
from rich.console import Console
from rich.prompt import Prompt, Confirm
from rich.panel import Panel
from rich import print as rprint

console = Console()

CONFIG_FILE = Path(__file__).parent / "config.json"


def load_config() -> dict:
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(config: dict):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)


def interactive_criteria(current: dict) -> dict:
    """Kullanıcıdan arama kriterlerini al."""
    console.print("\n[bold cyan]Arama Kriterleri[/] [dim](boş bırakırsan mevcut değer korunur)[/]\n")

    listing_type = Prompt.ask(
        "Tür (rent=kiralık / buy=satılık)",
        default=current.get("type", "rent"),
        choices=["rent", "buy"],
    )

    city = Prompt.ask("Şehir", default=current.get("city", "Berlin"))

    min_price = Prompt.ask("Min fiyat (€)", default=str(current.get("min_price", "")))
    max_price = Prompt.ask("Max fiyat (€)", default=str(current.get("max_price", "")))
    min_size = Prompt.ask("Min büyüklük (m²)", default=str(current.get("min_size", "")))
    max_size = Prompt.ask("Max büyüklük (m²)", default=str(current.get("max_size", "")))
    min_rooms = Prompt.ask("Min oda sayısı", default=str(current.get("min_rooms", "")))
    max_rooms = Prompt.ask("Max oda sayısı", default=str(current.get("max_rooms", "")))

    def to_num(val, fallback=None):
        try:
            return float(val) if val else fallback
        except ValueError:
            return fallback

    return {
        "type": listing_type,
        "city": city,
        "min_price": to_num(min_price),
        "max_price": to_num(max_price),
        "min_size": to_num(min_size),
        "max_size": to_num(max_size),
        "min_rooms": to_num(min_rooms),
        "max_rooms": to_num(max_rooms),
    }


def run_scrapers(criteria: dict, sites: dict, output: dict) -> list:
    from scrapers.immoscout24 import ImmoScout24Scraper
    from scrapers.immowelt import ImmoweltScraper
    from scrapers.kleinanzeigen import KleinanzeigenScraper
    from display import print_source_summary

    scraper_map = {
        "immoscout24": ("ImmobilienScout24", ImmoScout24Scraper),
        "immowelt": ("Immowelt", ImmoweltScraper),
        "kleinanzeigen": ("Kleinanzeigen", KleinanzeigenScraper),
    }

    max_results = output.get("max_results_per_site", 20)
    criteria_with_max = {**criteria, "max_results": max_results}

    all_listings = []

    console.print("\n[bold]Tarama başlıyor...[/]\n")

    for key, (name, ScraperClass) in scraper_map.items():
        if not sites.get(key, True):
            continue

        console.print(f"[dim]→ {name} taranıyor...[/]", end="")
        try:
            scraper = ScraperClass(criteria_with_max)
            listings = scraper.scrape()
            console.print(f"\r", end="")
            print_source_summary(name, len(listings))
            all_listings.extend(listings)
        except Exception as e:
            console.print(f"\r", end="")
            print_source_summary(name, 0, error=str(e))

    return all_listings


def export_results(listings: list, fmt: str = "json"):
    """Sonuçları dosyaya aktar."""
    from datetime import datetime
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    if fmt == "json":
        filename = f"results_{timestamp}.json"
        with open(filename, "w", encoding="utf-8") as f:
            json.dump([l.to_dict() for l in listings], f, indent=2, ensure_ascii=False)
        console.print(f"\n[green]Sonuçlar kaydedildi: [bold]{filename}[/][/]")

    elif fmt == "csv":
        import csv
        filename = f"results_{timestamp}.csv"
        if listings:
            fieldnames = listings[0].to_dict().keys()
            with open(filename, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for l in listings:
                    writer.writerow(l.to_dict())
            console.print(f"\n[green]Sonuçlar kaydedildi: [bold]{filename}[/][/]")


def main():
    parser = argparse.ArgumentParser(description="Almanya Emlak İlan Toplayıcı")
    parser.add_argument("--config", action="store_true", help="Sadece config dosyasını kullan, soru sorma")
    parser.add_argument("--export", choices=["json", "csv"], help="Sonuçları dosyaya aktar")
    parser.add_argument("--no-details", action="store_true", help="Detay URL'leri gösterme")
    args = parser.parse_args()

    console.print(Panel.fit(
        "[bold cyan]Almanya Emlak İlan Toplayıcı[/]\n"
        "[dim]ImmobilienScout24 • Immowelt • Kleinanzeigen[/]",
        border_style="cyan"
    ))

    config = load_config()

    if args.config:
        criteria = config["search"]
    else:
        criteria = interactive_criteria(config["search"])
        if Confirm.ask("\nKriterleri config olarak kaydet?", default=True):
            config["search"] = criteria
            save_config(config)
            console.print("[dim]Config güncellendi.[/]")

    sites = config.get("sites", {})
    output = config.get("output", {})

    from display import print_header, print_results
    print_header(criteria)

    listings = run_scrapers(criteria, sites, output)

    if not listings:
        console.print("\n[yellow]Hiç ilan bulunamadı. Kriterleri genişletmeyi dene.[/]")
        return

    show_description = output.get("show_description", True) and not args.no_details
    sort_by = output.get("sort_by", "price")
    print_results(listings, show_description=show_description, sort_by=sort_by)

    if args.export:
        export_results(listings, fmt=args.export)
    elif listings and Confirm.ask("\nSonuçları kaydet? (json/csv)"):
        fmt = Prompt.ask("Format", choices=["json", "csv"], default="json")
        export_results(listings, fmt=fmt)


if __name__ == "__main__":
    main()
