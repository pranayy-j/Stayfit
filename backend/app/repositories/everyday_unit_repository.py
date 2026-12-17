from collections.abc import Collection, Mapping, Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EverydayUnit, EverydayUnitAlias


class EverydayUnitRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_aliases(self, aliases: Collection[str]) -> dict[str, EverydayUnit]:
        """Units by exact alias, keyed by alias. Unknown aliases are left out."""
        result = await self.db.execute(
            select(EverydayUnitAlias.alias, EverydayUnit)
            .join(EverydayUnit, EverydayUnit.id == EverydayUnitAlias.unit_id)
            .where(EverydayUnitAlias.alias.in_(aliases))
        )
        return {alias: unit for alias, unit in result}

    async def get_by_names(self, names: Collection[str]) -> dict[str, EverydayUnit]:
        """Units by exact standard name, keyed by name. Unknown names are left out."""
        result = await self.db.scalars(select(EverydayUnit).where(EverydayUnit.name.in_(names)))
        return {unit.name: unit for unit in result}

    async def get_all(self) -> list[EverydayUnit]:
        """Every standard unit, by name."""
        return list(await self.db.scalars(select(EverydayUnit).order_by(EverydayUnit.name)))

    async def get_aliases_by_unit(self) -> dict[str, list[str]]:
        """Every alias, by the standard unit's name; a unit's own name is left out."""
        result = await self.db.execute(
            select(EverydayUnit.name, EverydayUnitAlias.alias)
            .join(EverydayUnit, EverydayUnit.id == EverydayUnitAlias.unit_id)
            .order_by(EverydayUnit.name, EverydayUnitAlias.alias)
        )
        aliases: dict[str, list[str]] = {}
        for name, alias in result:
            if alias != name:
                aliases.setdefault(name, []).append(alias)
        return aliases

    async def add_missing_units(self, rows: Sequence[Mapping[str, object]]) -> None:
        """Insert units, skipping any name another request inserted first."""
        if rows:
            await self.db.execute(
                insert(EverydayUnit).on_conflict_do_nothing(index_elements=["name"]), list(rows)
            )

    async def add_missing_aliases(self, rows: Sequence[Mapping[str, object]]) -> None:
        """Insert aliases, skipping any alias another request inserted first."""
        if rows:
            await self.db.execute(
                insert(EverydayUnitAlias).on_conflict_do_nothing(index_elements=["alias"]),
                list(rows),
            )
