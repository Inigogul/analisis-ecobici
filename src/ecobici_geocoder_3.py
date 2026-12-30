"""
ecobici_desde_api.py
────────────────────
Completa el CSV de estaciones Ecobici usando dos fuentes:

  1. API GBFS oficial  → lat/lon exactas de todas las estaciones
  2. Nominatim reverse → alcaldía y colonia a partir de las coords

Ventaja frente al geocoding por texto: las coordenadas son exactas,
por lo que el reverse geocoding casi nunca falla.

Uso:
    python ecobici_desde_api.py

Entrada:  ecobici_estaciones.csv   (el CSV original/parcial)
Salida:   ecobici_completo.csv
"""

import csv
import json
import re
import time
import urllib.parse
import urllib.request

# ── Archivos ──────────────────────────────────────────────────────────────────
INPUT_FILE  = "data/raw/ecobici_estaciones.csv"
OUTPUT_FILE = "ecobici_completo.csv"

# ── Fuentes de datos ──────────────────────────────────────────────────────────
GBFS_URL    = "https://gbfs.mex.lyftbikes.com/gbfs/es/station_information.json"
NOMINATIM   = "https://nominatim.openstreetmap.org/reverse"
USER_AGENT  = "EcobiciGeocoderMX/3.0 (uso académico)"
DELAY       = 1.1    # seg entre requests (mínimo Nominatim)
RETRY_DELAY = 6.0
MAX_RETRIES = 3


# ── HTTP helpers ──────────────────────────────────────────────────────────────
def fetch_json(url: str, headers: dict = None) -> dict | list | None:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print(f"  ⚠ 429 rate-limit — esperando {RETRY_DELAY}s...", flush=True)
                time.sleep(RETRY_DELAY)
            else:
                print(f"  ✗ HTTP {e.code} (intento {attempt})", flush=True)
                time.sleep(DELAY * 2)
        except Exception as ex:
            print(f"  ✗ Error: {ex} (intento {attempt})", flush=True)
            time.sleep(DELAY * 2)
    return None


# ── Paso 1: Descargar catálogo de la API GBFS ─────────────────────────────────
def obtener_catalogo_gbfs() -> dict:
    """
    Retorna un dict: numero_estacion (p.ej. 'CE-001') → {lat, lon, nombre_api}
    Normaliza el short_name a formato 'CE-NNN'.
    """
    print(f"Descargando catálogo de estaciones desde API GBFS...", flush=True)
    data = fetch_json(GBFS_URL)
    if not data:
        raise RuntimeError("No se pudo obtener el catálogo GBFS")

    catalogo = {}
    for st in data["data"]["stations"]:
        short = st.get("short_name", "")
        # Normalizar: "022" → "CE-022", "107" → "CE-107"
        if short.isdigit():
            clave = f"CE-{int(short):03d}"
        else:
            clave = f"CE-{short}"
        catalogo[clave] = {
            "lat":        str(st["lat"]),
            "lon":        str(st["lon"]),
            "nombre_api": st.get("name", ""),
        }

    print(f"  → {len(catalogo)} estaciones encontradas en la API\n", flush=True)
    return catalogo


# ── Paso 2: Reverse geocoding ─────────────────────────────────────────────────
def reverse_geocode(lat: str, lon: str) -> dict:
    params = urllib.parse.urlencode({
        "lat":             lat,
        "lon":             lon,
        "format":          "json",
        "addressdetails":  "1",
        "zoom":            "16",
        "accept-language": "es",
    })
    data = fetch_json(f"{NOMINATIM}?{params}")
    time.sleep(DELAY)

    if not data or "address" not in data:
        return {"alcaldia": "", "colonia": ""}

    addr = data["address"]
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
    return {"alcaldia": alcaldia, "colonia": colonia}


# ── Utilidad: normalizar claves del CSV para hacer match con la API ───────────
def normalizar_id(numero: str) -> list[str]:
    """
    Genera variantes del ID para buscar en el catálogo GBFS.
    Ej: 'CE-107-108' → ['CE-107', 'CE-108']
         'CE-001'    → ['CE-001']
    """
    m = re.match(r"CE-(\d+)(?:-(\d+))?", numero)
    if not m:
        return [numero]
    ids = [f"CE-{int(m.group(1)):03d}"]
    if m.group(2):
        ids.append(f"CE-{int(m.group(2)):03d}")
    return ids


# ── MAIN ──────────────────────────────────────────────────────────────────────
def main():
    # Leer CSV existente
    with open(INPUT_FILE, newline="", encoding="utf-8-sig") as f:
        filas = list(csv.DictReader(f))

    catalogo = obtener_catalogo_gbfs()

    # Identificar qué filas necesitan actualización
    necesitan = []
    for i, row in enumerate(filas):
        falta_coords = row.get("lat", "").strip() in ("", "ERROR")
        falta_alc    = row.get("alcaldia", "").strip() in ("", "ERROR", "nan")
        falta_col    = row.get("colonia", "").strip() in ("", "ERROR", "nan")
        if falta_coords or falta_alc or falta_col:
            necesitan.append(i)

    total     = len(filas)
    n_trabajo = len(necesitan)
    print(f"📋 Total estaciones en CSV:       {total}")
    print(f"   Estaciones que necesitan datos: {n_trabajo}")
    t_est = n_trabajo * DELAY / 60
    print(f"   Tiempo estimado:                ~{t_est:.0f} minutos\n")
    print("═" * 65)

    ok_coords = 0
    ok_alc    = 0
    sin_match = []

    for n, i in enumerate(necesitan, 1):
        row    = filas[i]
        num    = row["numero_estacion"].strip()
        variantes = normalizar_id(num)

        # Buscar en el catálogo GBFS
        entrada_api = None
        for v in variantes:
            if v in catalogo:
                entrada_api = catalogo[v]
                break

        if not entrada_api:
            sin_match.append(num)
            print(f"  [{n:>3}/{n_trabajo}] ⚠ {num:<12} — no encontrada en API", flush=True)
            continue

        # Actualizar coords si faltan
        lat = row.get("lat", "").strip()
        lon = row.get("lon", "").strip()
        if lat in ("", "ERROR"):
            filas[i]["lat"] = entrada_api["lat"]
            filas[i]["lon"] = entrada_api["lon"]
            lat = entrada_api["lat"]
            lon = entrada_api["lon"]
            ok_coords += 1

        # Reverse geocoding si falta alcaldía o colonia
        falta_alc = row.get("alcaldia", "").strip() in ("", "ERROR", "nan")
        falta_col = row.get("colonia", "").strip()  in ("", "ERROR", "nan")

        if falta_alc or falta_col:
            geo = reverse_geocode(lat, lon)
            if falta_alc and geo["alcaldia"]:
                filas[i]["alcaldia"] = geo["alcaldia"]
                ok_alc += 1
            if falta_col and geo["colonia"]:
                filas[i]["colonia"] = geo["colonia"]
        else:
            time.sleep(DELAY)  # respetar rate limit aunque no hagamos reverse

        alc_final = filas[i].get("alcaldia", "")
        col_final = filas[i].get("colonia", "")
        status    = "✓" if alc_final else "?"
        print(
            f"  [{n:>3}/{n_trabajo}] {status} {num:<12} "
            f"{alc_final:<28} {col_final}",
            flush=True,
        )

    # ── Guardar ───────────────────────────────────────────────────────────────
    campos = ["numero_estacion", "cruce", "alcaldia", "colonia", "lat", "lon"]
    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(filas)

    # ── Resumen ───────────────────────────────────────────────────────────────
    sin_alc_final = sum(1 for r in filas if not r.get("alcaldia", "").strip()
                        or r.get("alcaldia", "") in ("ERROR", "nan"))
    sin_col_final = sum(1 for r in filas if not r.get("colonia", "").strip()
                        or r.get("colonia", "") in ("ERROR", "nan"))

    print("\n" + "═" * 65)
    print(f"✅  CSV guardado en: {OUTPUT_FILE}")
    print(f"    Coords actualizadas desde API:  {ok_coords}")
    print(f"    Alcaldías completadas:          {ok_alc}")
    print(f"    Sin alcaldía al final:          {sin_alc_final}/{total}")
    print(f"    Sin colonia al final:           {sin_col_final}/{total}")
    if sin_match:
        print(f"\n    ⚠  No encontradas en API ({len(sin_match)}): {sin_match}")
    print("═" * 65)


if __name__ == "__main__":
    main()