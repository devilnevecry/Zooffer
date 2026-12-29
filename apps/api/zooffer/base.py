from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from .config import settings
from .db import Database, rows


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Ok(BaseModel):
    ok: bool = True


type Species = Literal["dog", "cat"]
type Locale = Literal["ru", "en"]


class Label(BaseModel):
    id: str
    ru: str
    en: str


class Breed(Label):
    species: Species


class Area(Label):
    lat: float
    lon: float
    city: str


class City(Label):
    lat: float
    lon: float
    zone: str


class Reference(BaseModel):
    cities: list[City]
    districts: list[Area]
    breeds: list[Breed]
    registration: bool
    email: bool
    telegram: bool
    policy: str
    breeding: bool
    catalog: bool
    local: bool


router = APIRouter()


@router.get("/reference")
def reference(db: Database) -> Reference:
    cfg = settings()
    cities = [
        City(**r)
        for r in rows(db, "SELECT * FROM city WHERE enabled OR %s ORDER BY id", (not cfg.external,))
    ]
    return Reference(
        cities=cities,
        districts=[
            Area(**r)
            for r in rows(
                db,
                "SELECT * FROM district WHERE city=ANY(%s) ORDER BY ru",
                ([c.id for c in cities],),
            )
        ],
        breeds=[Breed(**r) for r in rows(db, "SELECT * FROM breed ORDER BY species,ru")],
        registration=cfg.registration and bool(cities),
        email=bool(cfg.mailbox or cfg.smtp_host),
        telegram=bool(cfg.bot_token),
        policy=cfg.policy_version,
        breeding=cfg.breeding,
        catalog=cfg.catalog,
        local=not cfg.external,
    )
