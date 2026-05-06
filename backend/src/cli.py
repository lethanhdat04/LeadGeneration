"""Operator CLI for the lead pipeline.

Three subcommands:

    pipeline migrate         apply DB migrations
    pipeline demo            run a demo campaign with synthetic data
    pipeline serve           run the FastAPI app under uvicorn

The ``demo`` command is the one to know — it spins a full pipeline run
end-to-end with no external API calls.
"""

from __future__ import annotations

import asyncio
import os
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from src.config import get_settings
from src.db.client import get_db
from src.models.campaign import ICPDefinition
from src.utils.logging import configure_logging, get_logger
from src.workers.pipeline import run_campaign_sync

app = typer.Typer(add_completion=False, help="Lead pipeline operator CLI.")
console = Console()
log = get_logger(__name__)


@app.command()
def migrate() -> None:
    """Apply pending DB migrations."""
    configure_logging(get_settings().log_level)

    async def _run() -> None:
        db = get_db()
        await db.connect()
        try:
            applied = await db.run_migrations()
            console.print(f"[green]Applied {len(applied)} migration(s)[/]: {applied}")
        finally:
            await db.disconnect()

    asyncio.run(_run())


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", help="Bind address"),
    port: int = typer.Option(8000, help="Port"),
    reload: bool = typer.Option(False, help="Auto-reload (dev only)"),
) -> None:
    """Start the FastAPI server."""
    import uvicorn

    uvicorn.run(
        "src.main:app",
        host=host,
        port=port,
        reload=reload,
        log_level=get_settings().log_level.lower(),
    )


@app.command()
def demo(
    name: str = typer.Option("Demo: SaaS CTOs Q1 2026", help="Campaign name"),
    lead_count: int = typer.Option(50, help="Number of leads to generate"),
    no_db: bool = typer.Option(
        False, help="Skip DB writes (in-memory only — useful for smoke tests)"
    ),
) -> None:
    """Run a complete pipeline against synthetic data, no API keys needed."""
    os.environ["DEMO_MODE"] = "true"
    configure_logging(get_settings().log_level)

    icp = ICPDefinition(
        target_roles=["CTO", "VP Engineering"],
        company_size="10-50",
        industries=["SaaS", "DevTools"],
        geography=["United States"],
        signals=["recently raised Series A", "hiring engineers"],
    )

    async def _run() -> None:
        db = get_db()
        await db.connect()
        try:
            await db.run_migrations()
            campaign = await run_campaign_sync(
                db, name=name, icp=icp, lead_count=lead_count
            )
            _print_summary(campaign, db)
        finally:
            await db.disconnect()

    asyncio.run(_run())


def _print_summary(campaign: Any, db: Any) -> None:  # type: ignore[no-redef]
    """Pretty-print a one-page recap of the demo run."""
    table = Table(title=f"Campaign: {campaign.name}", show_header=True)
    table.add_column("Field", style="cyan")
    table.add_column("Value", style="white")
    s = campaign.stats
    table.add_row("Status", campaign.status.value)
    table.add_row("Raw leads", str(s.raw_leads))
    table.add_row("Enriched", str(s.enriched_leads))
    table.add_row("Qualified (≥7)", str(s.qualified_leads))
    table.add_row("Email drafts", str(s.email_drafts))
    table.add_row("Avg score", f"{s.avg_score}")
    table.add_row("Total tokens", str(s.total_tokens))
    table.add_row("Total cost (USD)", f"${s.total_cost_usd:.4f}")
    console.print(table)


# Re-export to keep type hints happy for the helper above.
from typing import Any  # noqa: E402


if __name__ == "__main__":
    app()
