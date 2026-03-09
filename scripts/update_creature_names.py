"""Update creature_species names/slugs/descriptions from tokemon JSON overrides.

Usage:
    uv run python scripts/update_creature_names.py          # apply changes
    uv run python scripts/update_creature_names.py --dry-run # preview without writing
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy import update

# Import all models so SQLAlchemy can resolve cross-module relationships
import src.modules.auth.models as _auth_models  # noqa: F401
import src.modules.characters.models as _char_models  # noqa: F401
import src.modules.currency.models as _currency_models  # noqa: F401
import src.modules.maps.models as _map_models  # noqa: F401
import src.modules.npcs.models as _npc_models  # noqa: F401
from src.db.session import AsyncSessionMaker
from src.modules.creature_species.models import CreatureSpecies

DATA_PATH = Path(__file__).parent / "data" / "tokemons.json"


def load_tokemon_overrides() -> dict[int, dict[str, Any]]:
    """Load tokemon JSON and return a dict keyed by pokedex_number."""
    with DATA_PATH.open() as f:
        entries: list[dict[str, Any]] = json.load(f)
    return {
        entry["pokedex_number"]: {
            "name": entry["name"],
            "slug": entry["name"].lower().replace(" ", "-"),
            "description": entry["description"],
        }
        for entry in entries
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="Update creature names to crypto theme")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing to DB")
    args = parser.parse_args()

    overrides = load_tokemon_overrides()
    logger.info("Loaded {} overrides from {}", len(overrides), DATA_PATH)

    async with AsyncSessionMaker() as session:
        updated = 0
        for pokedex_number, fields in sorted(overrides.items()):
            stmt = update(CreatureSpecies).where(CreatureSpecies.pokedex_number == pokedex_number).values(**fields)
            cursor = await session.execute(stmt)
            if cursor.rowcount:  # type: ignore[attr-defined]
                updated += 1
                logger.info(
                    "#{:>3d} → name={!r}, slug={!r}",
                    pokedex_number,
                    fields["name"],
                    fields["slug"],
                )
            else:
                logger.warning("#{} not found in DB, skipped", pokedex_number)

        if args.dry_run:
            await session.rollback()
            logger.info("Dry run — {} would be updated, all changes rolled back", updated)
        else:
            await session.commit()
            logger.info("Done — {} species updated", updated)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Interrupted")
        sys.exit(1)
    except Exception:
        import traceback

        traceback.print_exc()
        sys.exit(1)
