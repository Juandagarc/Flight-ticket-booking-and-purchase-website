"""Lugares de nacimiento válidos: municipios de Colombia (DANE) y países (ISO 3166-1).

Un lugar se guarda como "Municipio, Departamento" (hay municipios con el mismo nombre en
varios departamentos) o, para quien nació fuera de Colombia, como el nombre del país.
"""

import json
import unicodedata
from functools import cache
from pathlib import Path

_ARCHIVO = Path(__file__).with_name("lugares.json")


def _clave(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.lower().replace(",", " , ").split())


@cache
def _indices() -> tuple[dict[str, str], dict[str, list[str]]]:
    datos = json.loads(_ARCHIVO.read_text(encoding="utf-8"))
    exactos: dict[str, str] = {}
    por_municipio: dict[str, list[str]] = {}
    for departamento, municipios in datos["colombia"].items():
        for municipio in municipios:
            lugar = f"{municipio}, {departamento}"
            exactos[_clave(lugar)] = lugar
            por_municipio.setdefault(_clave(municipio), []).append(lugar)
    for pais in datos["paises"]:
        exactos[_clave(pais)] = pais
    return exactos, por_municipio


def normalizar(texto: str) -> str | None:
    """Devuelve el lugar con su escritura oficial, o None si no está en el catálogo.

    Acepta el municipio solo cuando no hay otro con el mismo nombre ("Pereira" pasa,
    "Armenia" no, porque existe en Quindío y en Antioquia).
    """
    exactos, por_municipio = _indices()
    clave = _clave(texto)
    if clave in exactos:
        return exactos[clave]
    opciones = por_municipio.get(clave, [])
    return opciones[0] if len(opciones) == 1 else None
