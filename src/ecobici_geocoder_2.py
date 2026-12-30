"""
ecobici_completar.py
────────────────────
Completa la información faltante del CSV de estaciones Ecobici.

Estrategias (en orden):
  1. Reverse geocoding  → para las 192 estaciones que ya tienen lat/lon
                          pero les falta alcaldía.
  2. Geocoding directo  → para las 483 sin datos, buscando el cruce tal cual.
  3. Geocoding con limpieza → si falla el directo, simplifica el texto
                          (quita prefijos tipo "AV.", "EJE N", etc.)
                          y reintenta con la calle principal.

Uso:
    python ecobici_completar.py

Entrada:  ecobici_estaciones.csv   (el archivo original)
Salida:   ecobici_completo.csv     (nuevo archivo con datos completados)
"""

import csv
import json
import re
import time
import urllib.parse
import urllib.request
from config import DATA_DIR

# ── Archivos ──────────────────────────────────────────────────────────────────
INPUT_FILE  = DATA_DIR / "raw/ecobici_estaciones.csv"
OUTPUT_FILE = "ecobici_completo.csv"

# ── Configuración Nominatim ───────────────────────────────────────────────────
NOMINATIM   = "https://nominatim.openstreetmap.org"
VIEWBOX     = "-99.35,19.20,-98.95,19.60"
USER_AGENT  = "EcobiciGeocoderMX/2.0 (uso académico)"
DELAY       = 1.1    # seg. entre requests (mínimo exigido por Nominatim)
RETRY_DELAY = 6.0    # pausa extra en caso de 429
MAX_RETRIES = 3


# ── Utilidades HTTP ───────────────────────────────────────────────────────────
def _get(url: str) -> list | dict | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print(f"    ⚠ 429 rate-limit — esperando {RETRY_DELAY}s...", flush=True)
                time.sleep(RETRY_DELAY)
            else:
                print(f"    ✗ HTTP {e.code} (intento {attempt})", flush=True)
                time.sleep(DELAY * 2)
        except Exception as ex:
            print(f"    ✗ Error: {ex} (intento {attempt})", flush=True)
            time.sleep(DELAY * 2)
    return None


# ── Extrae alcaldía y colonia de un bloque `address` de Nominatim ─────────────
def _parse_address(addr: dict) -> tuple[str, str]:
    alcaldia = (
        addr.get("city_district") or
        addr.get("county") or
        addr.get("state_district") or ""
    )
    colonia = (
        addr.get("suburb") or
        addr.get("neighbourhood") or
        addr.get("quarter") or
        addr.get("village") or ""
    )
    return alcaldia, colonia


# ── Estrategia 1: Reverse geocoding (lat/lon → alcaldía/colonia) ──────────────
def reverse_geocode(lat: str, lon: str) -> dict:
    params = urllib.parse.urlencode({
        "lat":            lat,
        "lon":            lon,
        "format":         "json",
        "addressdetails": "1",
        "zoom":           "16",
        "accept-language": "es",
    })
    url  = f"{NOMINATIM}/reverse?{params}"
    data = _get(url)
    time.sleep(DELAY)

    if not data or "address" not in data:
        return {}
    alcaldia, colonia = _parse_address(data["address"])
    return {"alcaldia": alcaldia, "colonia": colonia}


# ── Estrategia 2 & 3: Forward geocoding con query personalizable ──────────────
def forward_geocode(query: str) -> dict:
    params = urllib.parse.urlencode({
        "q":               f"{query}, Ciudad de México, México",
        "format":          "json",
        "addressdetails":  "1",
        "limit":           "1",
        "countrycodes":    "mx",
        "viewbox":         VIEWBOX,
        "bounded":         "1",
        "accept-language": "es",
    })
    url  = f"{NOMINATIM}/search?{params}"
    data = _get(url)
    time.sleep(DELAY)

    if not data:
        return {}
    alcaldia, colonia = _parse_address(data[0].get("address", {}))
    return {
        "alcaldia": alcaldia,
        "colonia":  colonia,
        "lat":      data[0].get("lat", ""),
        "lon":      data[0].get("lon", ""),
    }


# ── Limpieza de texto para el reintento ──────────────────────────────────────
_PREFIJOS = re.compile(
    r"\b(AV\.?|AVENIDA|EJE\s+\d+\s+\w+\.?|CALZADA|PRIVADA|CERRADA|"
    r"PROLONGACI[OÓ]N|PROL\.?|BOULEVARD|BLVD\.?|CIRCUITO|"
    r"DIAGONAL|PRIV\.?|CDA\.?)\s+",
    re.IGNORECASE,
)

def simplificar(cruce: str) -> list[str]:
    """
    Devuelve variantes del cruce para reintentar:
      - Sin prefijos tipo AV., EJE N, etc.
      - Solo la primera calle (antes del guión)
      - Solo la segunda calle (después del guión)
    """
    partes = re.split(r"\s*[-–]\s*", cruce, maxsplit=1)
    variantes = []
    for p in partes:
        limpio = _PREFIJOS.sub("", p).strip()
        if limpio and limpio != cruce:
            variantes.append(limpio)
    # Agrega también la primera y segunda calle solas (sin limpiar)
    if len(partes) == 2:
        variantes += [partes[0].strip(), partes[1].strip()]
    return list(dict.fromkeys(variantes))  # elimina duplicados


# ── Leer CSV ──────────────────────────────────────────────────────────────────
def leer_csv(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


# ── MAIN ──────────────────────────────────────────────────────────────────────
def main():
    filas = leer_csv(INPUT_FILE)
    total = len(filas)

    # Identificar qué filas necesitan qué
    necesita_alcaldia  = []   # tiene coords, falta alcaldía  → reverse
    necesita_todo      = []   # no tiene nada                 → forward

    for i, row in enumerate(filas):
        tiene_lat = row.get("lat", "").strip() not in ("", "ERROR")
        tiene_alc = row.get("alcaldia", "").strip() not in ("", "ERROR", "nan")

        if tiene_lat and not tiene_alc:
            necesita_alcaldia.append(i)
        elif not tiene_lat:
            necesita_todo.append(i)

    print(f"📋 Total estaciones: {total}")
    print(f"   🔁 Solo falta alcaldía (reverse geocoding): {len(necesita_alcaldia)}")
    print(f"   🔍 Sin coordenadas (forward geocoding):     {len(necesita_todo)}")
    t_est = (len(necesita_alcaldia) + len(necesita_todo) * 2) * DELAY / 60
    print(f"   ⏱ Tiempo estimado: ~{t_est:.0f} minutos\n")

    # ── Paso 1: Reverse geocoding ──────────────────────────────────────────
    print("═" * 60)
    print("PASO 1 — Reverse geocoding (coords → alcaldía/colonia)")
    print("═" * 60)

    ok_rev = 0
    for n, i in enumerate(necesita_alcaldia, 1):
        row = filas[i]
        resultado = reverse_geocode(row["lat"], row["lon"])
        if resultado.get("alcaldia"):
            filas[i]["alcaldia"] = resultado["alcaldia"]
            # Solo actualiza colonia si la actual está vacía
            if not row.get("colonia", "").strip():
                filas[i]["colonia"] = resultado.get("colonia", "")
            ok_rev += 1
            status = "✓"
        else:
            status = "?"

        print(
            f"  [{n:>3}/{len(necesita_alcaldia)}] {status} {row['numero_estacion']:<12} "
            f"{filas[i].get('alcaldia',''):<28} {filas[i].get('colonia','')}",
            flush=True,
        )

    print(f"\n  ✅ Completadas: {ok_rev}/{len(necesita_alcaldia)}\n")

    # ── Paso 2: Forward geocoding ──────────────────────────────────────────
    print("═" * 60)
    print("PASO 2 — Forward geocoding (cruce → coords/alcaldía/colonia)")
    print("═" * 60)

    ok_fwd = 0
    for n, i in enumerate(necesita_todo, 1):
        row   = filas[i]
        cruce = row["cruce"]

        # Intento directo
        resultado = forward_geocode(cruce)

        # Si no hay resultado, probar variantes simplificadas
        if not resultado.get("alcaldia"):
            for variante in simplificar(cruce):
                print(f"    ↩ Reintentando con: '{variante}'", flush=True)
                resultado = forward_geocode(variante)
                if resultado.get("alcaldia"):
                    break

        if resultado.get("alcaldia"):
            filas[i]["alcaldia"] = resultado["alcaldia"]
            filas[i]["colonia"]  = resultado.get("colonia", "")
            filas[i]["lat"]      = resultado.get("lat", "")
            filas[i]["lon"]      = resultado.get("lon", "")
            ok_fwd += 1
            status = "✓"
        else:
            status = "?"

        print(
            f"  [{n:>3}/{len(necesita_todo)}] {status} {row['numero_estacion']:<12} "
            f"{filas[i].get('alcaldia',''):<28} {filas[i].get('colonia','')}",
            flush=True,
        )

    print(f"\n  ✅ Completadas: {ok_fwd}/{len(necesita_todo)}\n")

    # ── Guardar resultado ──────────────────────────────────────────────────
    campos = ["numero_estacion", "cruce", "alcaldia", "colonia", "lat", "lon"]
    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(filas)

    # Estadísticas finales
    sin_alc = sum(1 for r in filas if not r.get("alcaldia", "").strip())
    print("═" * 60)
    print(f"✅ CSV guardado en: {OUTPUT_FILE}")
    print(f"   Estaciones con alcaldía: {total - sin_alc}/{total}")
    print(f"   Estaciones aún vacías:   {sin_alc}")
    print("═" * 60)


if __name__ == "__main__":
    main()