"""Typed data models for the Styr API v1."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class StyrFeatures:
    """Optional services reported by GET /api/v1/info."""

    web_push: bool
    ha_spiegelung: bool
    metriken: bool
    open_food_facts: bool
    oidc: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrFeatures:
        """Parse feature flags from API payload."""
        return cls(
            web_push=bool(data.get("web_push", False)),
            ha_spiegelung=bool(data.get("ha_spiegelung", False)),
            metriken=bool(data.get("metriken", False)),
            open_food_facts=bool(data.get("open_food_facts", False)),
            oidc=bool(data.get("oidc", False)),
        )


@dataclass(frozen=True, slots=True)
class StyrInfo:
    """Instance metadata from GET /api/v1/info."""

    version: str
    instanz_id: str
    haushalt_name: str | None
    funktionen: StyrFeatures
    # Address for browsers, and the page of the app in Home Assistant.
    # Older Styr releases send neither.
    link: str | None = None
    ha_pfad: str | None = None
    freigaben: dict[str, bool] | None = None

    def allows(self, *permissions: str) -> bool:
        """Only legacy keys without a grant list have full access."""
        grants = self.freigaben
        return grants is None or all(grants.get(key) is True for key in permissions)


    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrInfo:
        """Parse instance info from API payload."""
        # Older Styr releases did not include the app identifier.
        if data.get("app", "styr") != "styr":
            raise ValueError("Expected Styr instance metadata")
        instance_id = data["instanz_id"]
        if not isinstance(instance_id, str) or not instance_id.strip():
            raise ValueError("Missing Styr instance ID")
        features = data.get("funktionen", {})
        if not isinstance(features, dict):
            raise TypeError("Invalid Styr feature flags")
        grants = data.get("freigaben")
        if "freigaben" in data and (
            not isinstance(grants, dict) or any(type(v) is not bool for v in grants.values())
        ):
            raise ValueError("Invalid Styr permissions")
        raw_name = data.get("haushalt_name")
        link, ha_pfad = data.get("link"), data.get("ha_pfad")
        return cls(
            version=str(data["version"]),
            instanz_id=instance_id,
            freigaben=grants,
            haushalt_name=str(raw_name) if isinstance(raw_name, str) and raw_name else None,
            funktionen=StyrFeatures.from_dict(features),
            link=link if isinstance(link, str) and link else None,
            ha_pfad=ha_pfad if isinstance(ha_pfad, str) and ha_pfad else None,
        )


@dataclass(frozen=True, slots=True)
class StyrTodayMeal:
    """Single meal planned for today in GET /api/v1/heute."""

    id: str
    name: str
    rezept_id: str | None
    bild_url: str | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrTodayMeal:
        """Parse meal entry from API payload."""
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            rezept_id=str(data["rezept_id"]) if data.get("rezept_id") else None,
            bild_url=str(data["bild_url"]) if data.get("bild_url") else None,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "id": self.id,
            "name": self.name,
            "rezept_id": self.rezept_id,
            "bild_url": self.bild_url,
        }


@dataclass(frozen=True, slots=True)
class StyrMissingIngredient:
    """Missing ingredient for today's meals."""

    lebensmittel_id: str
    name: str
    menge: float | None
    einheit: str | None
    vorhanden: float | None
    zustand: str
    auf_der_liste: bool | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrMissingIngredient:
        """Parse missing ingredient from API payload."""
        return cls(
            lebensmittel_id=str(data["lebensmittel_id"]),
            name=str(data["name"]),
            menge=float(data["menge"]) if data.get("menge") is not None else None,
            einheit=str(data["einheit"]) if data.get("einheit") is not None else None,
            vorhanden=float(data["vorhanden"]) if data.get("vorhanden") is not None else None,
            zustand=str(data["zustand"]),
            auf_der_liste=data.get("auf_der_liste"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "lebensmittel_id": self.lebensmittel_id,
            "name": self.name,
            "menge": self.menge,
            "einheit": self.einheit,
            "vorhanden": self.vorhanden,
            "zustand": self.zustand,
            "auf_der_liste": self.auf_der_liste,
        }


@dataclass(frozen=True, slots=True)
class StyrExpiringItem:
    """Expiring stock item from GET /api/v1/heute."""

    vorrat_id: str
    lebensmittel_id: str
    name: str
    menge: float
    einheit: str
    ort: str | None
    haltbar_bis: str
    tage_bis: int
    ort_name: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrExpiringItem:
        """Parse expiring item from API payload."""
        return cls(
            vorrat_id=str(data["vorrat_id"]),
            lebensmittel_id=str(data["lebensmittel_id"]),
            name=str(data["name"]),
            menge=float(data["menge"]),
            einheit=str(data["einheit"]),
            ort=str(data["ort"]) if data.get("ort") is not None else None,
            ort_name=str(data["ort_name"]) if data.get("ort_name") is not None else None,
            haltbar_bis=str(data["haltbar_bis"]),
            tage_bis=int(data["tage_bis"]),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        result: dict[str, Any] = {
            "vorrat_id": self.vorrat_id,
            "lebensmittel_id": self.lebensmittel_id,
            "name": self.name,
            "menge": self.menge,
            "einheit": self.einheit,
            "ort": self.ort,
            "haltbar_bis": self.haltbar_bis,
            "tage_bis": self.tage_bis,
        }
        if self.ort_name is not None:
            result["ort_name"] = self.ort_name
        return result


@dataclass(frozen=True, slots=True)
class StyrWeekDay:
    """Upcoming day preview from GET /api/v1/heute."""

    datum: str
    essen: list[str]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrWeekDay:
        """Parse week preview item."""
        return cls(
            datum=str(data["datum"]),
            essen=[str(item) for item in data.get("essen") or []],
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {"datum": self.datum, "essen": list(self.essen)}


@dataclass(frozen=True, slots=True)
class StyrCookingTimer:
    """Active cooking timer in GET /api/v1/heute."""

    id: str
    rest_ms: float

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrCookingTimer:
        """Parse timer entry."""
        return cls(id=str(data["id"]), rest_ms=float(data["rest_ms"]))

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {"id": self.id, "rest_ms": self.rest_ms}


@dataclass(frozen=True, slots=True)
class StyrCookingSession:
    """Active cooking session in GET /api/v1/heute."""

    rezept_id: str
    titel: str
    schritt: int
    schritte: int
    text: str | None
    timer: list[StyrCookingTimer]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrCookingSession:
        """Parse active cooking session from GET /api/v1/heute."""
        return cls(
            rezept_id=str(data.get("rezept_id") or data.get("rezeptId", "")),
            titel=str(data["titel"]),
            schritt=int(data["schritt"]),
            schritte=int(data["schritte"]),
            text=str(data["text"]) if data.get("text") is not None else None,
            timer=[StyrCookingTimer.from_dict(t) for t in data.get("timer") or []],
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "rezept_id": self.rezept_id,
            "titel": self.titel,
            "schritt": self.schritt,
            "schritte": self.schritte,
            "text": self.text,
            "timer": [t.to_dict() for t in self.timer],
        }


@dataclass(frozen=True, slots=True)
class StyrToday:
    """Daily overview from GET /api/v1/heute."""

    heute: str
    essen_heute: list[StyrTodayMeal]
    fehlt_fuer_heute: list[StyrMissingIngredient]
    liste_offen_anzahl: int
    liste_offen: list[str]
    vorrat_nachschub_anzahl: int
    vorrat_nachschub: list[str]
    vorrat_eingang_anzahl: int
    ablaufend_anzahl: int
    ablaufend: list[StyrExpiringItem]
    woche: list[StyrWeekDay]
    bald_dran: list[str]
    kochen: list[StyrCookingSession]
    zahlen: dict[str, int] = field(default_factory=dict)
    omitted: frozenset[str] = frozenset()

    def count(self, key: str) -> int:
        """Use explicit totals when the server withholds individual details."""
        if key in self.zahlen:
            return self.zahlen[key]
        return {
            "abgelaufen": sum(a.tage_bis < 0 for a in self.ablaufend),
            "ablauf_heute": sum(a.tage_bis == 0 for a in self.ablaufend),
            "essen_heute": len(self.essen_heute),
            "fehlt_heute": len(self.fehlt_fuer_heute),
            "bald_dran": len(self.bald_dran),
            "kochen": len(self.kochen),
            "timer": sum(len(session.timer) for session in self.kochen),
        }[key]


    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrToday:
        """Parse daily overview from API payload."""
        totals = data.get("zahlen", {})
        if not isinstance(totals, dict) or any(
            type(n) is not int or n < 0 for n in totals.values()
        ):
            raise ValueError("Invalid Styr counts")
        return cls(
            omitted=frozenset({
                "essen_heute", "fehlt_fuer_heute", "liste_offen", "vorrat_nachschub",
                "ablaufend", "woche", "bald_dran", "kochen",
            }.difference(data)),
            zahlen=totals,
            heute=str(data["heute"]),
            essen_heute=[StyrTodayMeal.from_dict(m) for m in data.get("essen_heute") or []],
            fehlt_fuer_heute=[
                StyrMissingIngredient.from_dict(i) for i in data.get("fehlt_fuer_heute") or []
            ],
            liste_offen_anzahl=int(data["liste_offen_anzahl"]),
            liste_offen=[str(i) for i in data.get("liste_offen") or []],
            vorrat_nachschub_anzahl=int(data["vorrat_nachschub_anzahl"]),
            vorrat_nachschub=[str(i) for i in data.get("vorrat_nachschub") or []],
            vorrat_eingang_anzahl=int(data["vorrat_eingang_anzahl"]),
            ablaufend_anzahl=int(data["ablaufend_anzahl"]),
            ablaufend=[StyrExpiringItem.from_dict(e) for e in data.get("ablaufend") or []],
            woche=[StyrWeekDay.from_dict(w) for w in data.get("woche") or []],
            bald_dran=[str(b) for b in data.get("bald_dran") or []],
            kochen=[StyrCookingSession.from_dict(k) for k in data.get("kochen") or []],
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict for service responses."""
        result: dict[str, Any] = {
            **({"zahlen": self.zahlen} if self.zahlen else {}),
            "heute": self.heute,
            "essen_heute": [m.to_dict() for m in self.essen_heute],
            "fehlt_fuer_heute": [i.to_dict() for i in self.fehlt_fuer_heute],
            "liste_offen_anzahl": self.liste_offen_anzahl,
            "liste_offen": list(self.liste_offen),
            "vorrat_nachschub_anzahl": self.vorrat_nachschub_anzahl,
            "vorrat_nachschub": list(self.vorrat_nachschub),
            "vorrat_eingang_anzahl": self.vorrat_eingang_anzahl,
            "ablaufend_anzahl": self.ablaufend_anzahl,
            "ablaufend": [e.to_dict() for e in self.ablaufend],
            "woche": [w.to_dict() for w in self.woche],
            "bald_dran": list(self.bald_dran),
            "kochen": [k.to_dict() for k in self.kochen],
        }
        return {key: value for key, value in result.items() if key not in self.omitted}


@dataclass(frozen=True, slots=True)
class StyrShoppingItem:
    """Single shopping list item from /api/v1/liste."""

    id: str
    lebensmittel_id: str | None
    name: str
    menge: float | None
    einheit: str | None
    menge_text: str | None
    notiz: str | None
    kategorie: str
    laden: str | None
    erledigt: bool
    erledigt_am: str | None
    hinzugefuegt_am: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrShoppingItem:
        """Parse shopping item from API payload."""
        return cls(
            id=str(data["id"]),
            lebensmittel_id=str(data["lebensmittel_id"]) if data.get("lebensmittel_id") else None,
            name=str(data["name"]),
            menge=float(data["menge"]) if data.get("menge") is not None else None,
            einheit=str(data["einheit"]) if data.get("einheit") is not None else None,
            menge_text=str(data["menge_text"]) if data.get("menge_text") is not None else None,
            notiz=str(data["notiz"]) if data.get("notiz") is not None else None,
            kategorie=str(data.get("kategorie", "sonstiges")),
            laden=str(data["laden"]) if data.get("laden") is not None else None,
            erledigt=bool(data.get("erledigt", False)),
            erledigt_am=str(data["erledigt_am"]) if data.get("erledigt_am") is not None else None,
            hinzugefuegt_am=str(data["hinzugefuegt_am"]),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "id": self.id,
            "lebensmittel_id": self.lebensmittel_id,
            "name": self.name,
            "menge": self.menge,
            "einheit": self.einheit,
            "menge_text": self.menge_text,
            "notiz": self.notiz,
            "kategorie": self.kategorie,
            "laden": self.laden,
            "erledigt": self.erledigt,
            "erledigt_am": self.erledigt_am,
            "hinzugefuegt_am": self.hinzugefuegt_am,
        }


@dataclass(frozen=True, slots=True)
class StyrShoppingList:
    """Full shopping list from GET /api/v1/liste."""

    offen: list[StyrShoppingItem] = field(default_factory=list)
    erledigt: list[StyrShoppingItem] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrShoppingList:
        """Parse shopping list from API payload."""
        return cls(
            offen=[StyrShoppingItem.from_dict(i) for i in data.get("offen") or []],
            erledigt=[StyrShoppingItem.from_dict(i) for i in data.get("erledigt") or []],
        )


@dataclass(frozen=True, slots=True)
class StyrAddItemResult:
    """Response from POST /api/v1/liste."""

    posten: StyrShoppingItem
    schon_drauf: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrAddItemResult:
        """Parse add item result."""
        return cls(
            posten=StyrShoppingItem.from_dict(data["posten"]),
            schon_drauf=bool(data.get("schon_drauf", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "posten": self.posten.to_dict(),
            "schon_drauf": self.schon_drauf,
        }


@dataclass(frozen=True, slots=True)
class StyrStockItem:
    """Single stock row from GET /api/v1/vorrat."""

    id: str
    lebensmittel_id: str
    name: str
    kategorie: str
    menge: float
    einheit: str
    mindestmenge: float | None
    ort: str | None
    ort_name: str
    haltbar_bis: str | None
    tage_bis: int | None
    zustand: str
    braucht_nachschub: bool
    steht_auf_der_liste: bool | None
    notiz: str | None
    geaendert_am: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrStockItem:
        """Parse stock row from API payload."""
        return cls(
            id=str(data["id"]),
            lebensmittel_id=str(data["lebensmittel_id"]),
            name=str(data["name"]),
            kategorie=str(data["kategorie"]),
            menge=float(data["menge"]),
            einheit=str(data["einheit"]),
            mindestmenge=(
                float(data["mindestmenge"]) if data.get("mindestmenge") is not None else None
            ),
            ort=str(data["ort"]) if data.get("ort") is not None else None,
            ort_name=str(data["ort_name"]),
            haltbar_bis=str(data["haltbar_bis"]) if data.get("haltbar_bis") is not None else None,
            tage_bis=int(data["tage_bis"]) if data.get("tage_bis") is not None else None,
            zustand=str(data["zustand"]),
            braucht_nachschub=bool(data.get("braucht_nachschub", False)),
            steht_auf_der_liste=data.get("steht_auf_der_liste"),
            notiz=str(data["notiz"]) if data.get("notiz") is not None else None,
            geaendert_am=str(data["geaendert_am"]),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "id": self.id,
            "lebensmittel_id": self.lebensmittel_id,
            "name": self.name,
            "kategorie": self.kategorie,
            "menge": self.menge,
            "einheit": self.einheit,
            "mindestmenge": self.mindestmenge,
            "ort": self.ort,
            "ort_name": self.ort_name,
            "haltbar_bis": self.haltbar_bis,
            "tage_bis": self.tage_bis,
            "zustand": self.zustand,
            "braucht_nachschub": self.braucht_nachschub,
            "steht_auf_der_liste": self.steht_auf_der_liste,
            "notiz": self.notiz,
            "geaendert_am": self.geaendert_am,
        }


@dataclass(frozen=True, slots=True)
class StyrStock:
    """Stock listing from GET /api/v1/vorrat."""

    bestand: list[StyrStockItem] = field(default_factory=list)
    nachschub_anzahl: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrStock:
        """Parse stock response."""
        return cls(
            bestand=[StyrStockItem.from_dict(i) for i in data.get("bestand") or []],
            nachschub_anzahl=int(data.get("nachschub_anzahl", 0)),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "bestand": [i.to_dict() for i in self.bestand],
            "nachschub_anzahl": self.nachschub_anzahl,
        }


@dataclass(frozen=True, slots=True)
class StyrBookingResult:
    """Response from POST /api/v1/vorrat/buchen."""

    ergebnis: str
    buchung_id: str
    vorrat_id: str | None
    lebensmittel_id: str
    menge_gebucht: float
    vorher: float
    nachher: float
    einheit: str
    doppelt: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrBookingResult:
        """Parse booking result."""
        return cls(
            ergebnis=str(data["ergebnis"]),
            buchung_id=str(data["buchung_id"]),
            vorrat_id=str(data["vorrat_id"]) if data.get("vorrat_id") else None,
            lebensmittel_id=str(data["lebensmittel_id"]),
            menge_gebucht=float(data["menge_gebucht"]),
            vorher=float(data["vorher"]),
            nachher=float(data["nachher"]),
            einheit=str(data["einheit"]),
            doppelt=bool(data.get("doppelt", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "ergebnis": self.ergebnis,
            "buchung_id": self.buchung_id,
            "vorrat_id": self.vorrat_id,
            "lebensmittel_id": self.lebensmittel_id,
            "menge_gebucht": self.menge_gebucht,
            "vorher": self.vorher,
            "nachher": self.nachher,
            "einheit": self.einheit,
            "doppelt": self.doppelt,
        }


@dataclass(frozen=True, slots=True)
class StyrUndoBookingResult:
    """Response from POST /api/v1/vorrat/rueckgaengig."""

    zurueckgenommen: bool
    buchung_id: str
    vorrat_id: str | None
    lebensmittel_id: str
    menge: float
    einheit: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrUndoBookingResult:
        """Parse undo booking result."""
        return cls(
            zurueckgenommen=bool(data["zurueckgenommen"]),
            buchung_id=str(data["buchung_id"]),
            vorrat_id=str(data["vorrat_id"]) if data.get("vorrat_id") else None,
            lebensmittel_id=str(data["lebensmittel_id"]),
            menge=float(data["menge"]),
            einheit=str(data["einheit"]),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "zurueckgenommen": self.zurueckgenommen,
            "buchung_id": self.buchung_id,
            "vorrat_id": self.vorrat_id,
            "lebensmittel_id": self.lebensmittel_id,
            "menge": self.menge,
            "einheit": self.einheit,
        }


@dataclass(frozen=True, slots=True)
class StyrMealPlanEntry:
    """Single planned meal from /api/v1/essensplan."""

    id: str
    datum: str
    position: int
    rezept_id: str | None
    freitext: str | None
    name: str
    hat_bild: bool
    bild_url: str | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrMealPlanEntry:
        """Parse meal plan entry."""
        return cls(
            id=str(data["id"]),
            datum=str(data["datum"]),
            position=int(data["position"]),
            rezept_id=str(data["rezept_id"]) if data.get("rezept_id") else None,
            freitext=str(data["freitext"]) if data.get("freitext") is not None else None,
            name=str(data["name"]),
            hat_bild=bool(data.get("hat_bild", False)),
            bild_url=str(data["bild_url"]) if data.get("bild_url") else None,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "id": self.id,
            "datum": self.datum,
            "position": self.position,
            "rezept_id": self.rezept_id,
            "freitext": self.freitext,
            "name": self.name,
            "hat_bild": self.hat_bild,
            "bild_url": self.bild_url,
        }


@dataclass(frozen=True, slots=True)
class StyrMealPlanNeed:
    """Calculated ingredient need from GET /api/v1/essensplan."""

    lebensmittel_id: str
    name: str
    menge: float | None
    einheit: str | None
    vorhanden: float | None
    zustand: str
    steht_auf_der_liste: bool | None
    rezepte: list[str]
    fehlt_noch: bool | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrMealPlanNeed:
        """Parse ingredient need."""
        return cls(
            lebensmittel_id=str(data["lebensmittel_id"]),
            name=str(data["name"]),
            menge=float(data["menge"]) if data.get("menge") is not None else None,
            einheit=str(data["einheit"]) if data.get("einheit") is not None else None,
            vorhanden=float(data["vorhanden"]) if data.get("vorhanden") is not None else None,
            zustand=str(data["zustand"]),
            steht_auf_der_liste=data.get("steht_auf_der_liste"),
            rezepte=[str(r) for r in data.get("rezepte") or []],
            fehlt_noch=data.get("fehlt_noch"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "lebensmittel_id": self.lebensmittel_id,
            "name": self.name,
            "menge": self.menge,
            "einheit": self.einheit,
            "vorhanden": self.vorhanden,
            "zustand": self.zustand,
            "steht_auf_der_liste": self.steht_auf_der_liste,
            "rezepte": list(self.rezepte),
            **({"fehlt_noch": self.fehlt_noch} if self.fehlt_noch is not None else {}),
        }


@dataclass(frozen=True, slots=True)
class StyrMealPlan:
    """Meal plan response from GET /api/v1/essensplan."""

    von: str
    bis: str
    eintraege: list[StyrMealPlanEntry] = field(default_factory=list)
    bedarf: list[StyrMealPlanNeed] = field(default_factory=list)
    fehlt_anzahl: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrMealPlan:
        """Parse meal plan response."""
        return cls(
            von=str(data["von"]),
            bis=str(data["bis"]),
            eintraege=[StyrMealPlanEntry.from_dict(e) for e in data.get("eintraege") or []],
            bedarf=[StyrMealPlanNeed.from_dict(b) for b in data.get("bedarf") or []],
            fehlt_anzahl=int(data.get("fehlt_anzahl", 0)),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "von": self.von,
            "bis": self.bis,
            "eintraege": [e.to_dict() for e in self.eintraege],
            "bedarf": [b.to_dict() for b in self.bedarf],
            "fehlt_anzahl": self.fehlt_anzahl,
        }


@dataclass(frozen=True, slots=True)
class StyrRecipeSummary:
    """Recipe summary from GET /api/v1/rezepte."""

    id: str
    name: str
    beschreibung: str | None
    portionen: int
    dauer_minuten: int | None
    quelle: str | None
    hat_bild: bool
    bild_url: str | None
    zutaten_anzahl: int
    zuletzt_geplant: str | None
    demnaechst_geplant: str | None
    kochbar: str
    fehlend_anzahl: int | None
    geaendert_am: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrRecipeSummary:
        """Parse recipe summary."""
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            beschreibung=(
                str(data["beschreibung"]) if data.get("beschreibung") is not None else None
            ),
            portionen=int(data["portionen"]),
            dauer_minuten=(
                int(data["dauer_minuten"]) if data.get("dauer_minuten") is not None else None
            ),
            quelle=str(data["quelle"]) if data.get("quelle") is not None else None,
            hat_bild=bool(data.get("hat_bild", False)),
            bild_url=str(data["bild_url"]) if data.get("bild_url") else None,
            zutaten_anzahl=int(data.get("zutaten_anzahl", 0)),
            zuletzt_geplant=(
                str(data["zuletzt_geplant"]) if data.get("zuletzt_geplant") is not None else None
            ),
            demnaechst_geplant=(
                str(data["demnaechst_geplant"])
                if data.get("demnaechst_geplant") is not None
                else None
            ),
            kochbar=str(data.get("kochbar", "unklar")),
            fehlend_anzahl=(
                int(data["fehlend_anzahl"]) if data.get("fehlend_anzahl") is not None else None
            ),
            geaendert_am=str(data["geaendert_am"]),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "id": self.id,
            "name": self.name,
            "beschreibung": self.beschreibung,
            "portionen": self.portionen,
            "dauer_minuten": self.dauer_minuten,
            "quelle": self.quelle,
            "hat_bild": self.hat_bild,
            "bild_url": self.bild_url,
            "zutaten_anzahl": self.zutaten_anzahl,
            "zuletzt_geplant": self.zuletzt_geplant,
            "demnaechst_geplant": self.demnaechst_geplant,
            "kochbar": self.kochbar,
            "fehlend_anzahl": self.fehlend_anzahl,
            "geaendert_am": self.geaendert_am,
        }


@dataclass(frozen=True, slots=True)
class StyrRecipeIngredient:
    """Single ingredient in GET /api/v1/rezepte/{id}."""

    id: str
    lebensmittel_id: str | None
    name: str
    menge: float | None
    einheit: str | None
    status: str | None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrRecipeIngredient:
        """Parse recipe ingredient."""
        return cls(
            id=str(data["id"]),
            lebensmittel_id=str(data["lebensmittel_id"]) if data.get("lebensmittel_id") else None,
            name=str(data["name"]),
            menge=float(data["menge"]) if data.get("menge") is not None else None,
            einheit=str(data["einheit"]) if data.get("einheit") is not None else None,
            status=str(data["status"]) if data.get("status") is not None else None,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "id": self.id,
            "lebensmittel_id": self.lebensmittel_id,
            "name": self.name,
            "menge": self.menge,
            "einheit": self.einheit,
            "status": self.status,
        }


@dataclass(frozen=True, slots=True)
class StyrRecipeDetail:
    """Full recipe details from GET /api/v1/rezepte/{id}."""

    id: str
    name: str
    beschreibung: str | None
    portionen: int
    dauer_minuten: int | None
    anleitung: str | None
    quelle: str | None
    hat_bild: bool
    bild_url: str | None
    zuletzt_geplant: str | None
    demnaechst_geplant: str | None
    einkaufsstand: str
    angelegt_am: str
    geaendert_am: str
    zutaten: list[StyrRecipeIngredient] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StyrRecipeDetail:
        """Parse recipe detail."""
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            beschreibung=(
                str(data["beschreibung"]) if data.get("beschreibung") is not None else None
            ),
            portionen=int(data["portionen"]),
            dauer_minuten=(
                int(data["dauer_minuten"]) if data.get("dauer_minuten") is not None else None
            ),
            anleitung=str(data["anleitung"]) if data.get("anleitung") is not None else None,
            quelle=str(data["quelle"]) if data.get("quelle") is not None else None,
            hat_bild=bool(data.get("hat_bild", False)),
            bild_url=str(data["bild_url"]) if data.get("bild_url") else None,
            zuletzt_geplant=(
                str(data["zuletzt_geplant"]) if data.get("zuletzt_geplant") is not None else None
            ),
            demnaechst_geplant=(
                str(data["demnaechst_geplant"])
                if data.get("demnaechst_geplant") is not None
                else None
            ),
            einkaufsstand=str(data.get("einkaufsstand", "offen")),
            angelegt_am=str(data["angelegt_am"]),
            geaendert_am=str(data["geaendert_am"]),
            zutaten=[StyrRecipeIngredient.from_dict(z) for z in data.get("zutaten") or []],
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "id": self.id,
            "name": self.name,
            "beschreibung": self.beschreibung,
            "portionen": self.portionen,
            "dauer_minuten": self.dauer_minuten,
            "anleitung": self.anleitung,
            "quelle": self.quelle,
            "hat_bild": self.hat_bild,
            "bild_url": self.bild_url,
            "zuletzt_geplant": self.zuletzt_geplant,
            "demnaechst_geplant": self.demnaechst_geplant,
            "einkaufsstand": self.einkaufsstand,
            "angelegt_am": self.angelegt_am,
            "geaendert_am": self.geaendert_am,
            "zutaten": [z.to_dict() for z in self.zutaten],
        }


@dataclass(frozen=True, slots=True)
class StyrImageResult:
    """Recipe photo response from GET /api/v1/rezepte/{id}/bild."""

    data: bytes | None
    content_type: str | None
    etag: str | None
    not_modified: bool = False


@dataclass(frozen=True, slots=True)
class StyrSseEvent:
    """Single Server-Sent Event from GET /api/v1/ereignisse."""

    event_type: str
    data: dict[str, Any]
