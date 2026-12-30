# Análisis de Ecobici en la Ciudad de México

¿Cuánto le aporta Ecobici a la ciudad en movilidad y en emisiones? Este proyecto usa datos públicos de viajes, estaciones y ciclovías para responderlo.

**Respuesta corta:** en 2025 se hicieron unos 20 millones de viajes en Ecobici, en su mayoría cortos y en horarios de trabajo o escuela. El CO₂ que evita es real, pero muy pequeño frente a las emisiones del transporte. Su principal aporte es la movilidad.

![Viajes mensuales de Ecobici](figures/viajes_vs_fecha.png)

## Hallazgos

- **El uso creció mucho hasta 2024 y luego bajó.** En junio de 2026 hubo 27 % menos viajes que en mayo de 2024. No se debe a cambios en la red: en las 481 estaciones activas durante todo el periodo, la caída fue de 30 %. El descenso se está moderando, con una baja anual de 17.6 % en noviembre de 2025 y de 5.4 % en junio de 2026.
- **Se usa para viajes cortos y cotidianos.** La mitad dura unos 12 minutos o menos, y los picos entre semana son a las 8 y a las 18 horas.
- **El desbalance se concentra en pocas estaciones.** En Buenavista (271-272) llegaron en 2025 unas 290 bicis más al día de las que salieron. Varias estaciones del poniente y surponiente pierden bicis de forma sistemática.
- **No se detecta más uso de Ecobici cerca de las ciclovías nuevas de 2024.** A menos de 300 m, el efecto estimado es de −4 %, con un intervalo de 95 % de −9 % a +1 %. A menos de 500 m también es de −4 %, y ahí la baja sí es estadísticamente significativa. Son pocas estaciones y otros cambios de la zona pueden influir, así que no prueba que las ciclovías reduzcan el uso.
- **Ecobici evitó unas 944 toneladas brutas de CO₂ en 2025** en el escenario medio, con un rango de 366 a 2,439. Es cerca de 0.003 % de lo que [emite el transporte del Valle de México](https://www.jornada.com.mx/2023/08/12/capital/024n1cap). El resultado depende sobre todo de cuántos viajes sustituyen al auto o al taxi.

![Balance de estaciones en 2025](figures/balance_estaciones.png)

![Escenarios de CO₂ evitado](figures/co2_escenarios.png)

## Notebooks

| Notebook | Qué hace |
|---|---|
| `00_catalogo_estaciones` | Asigna coordenadas oficiales, colonia y alcaldía a cada estación |
| `01_uso_ecobicis` | Convierte los viajes a Parquet y analiza su evolución, horarios y duración |
| `02_balance_estaciones` | Identifica qué estaciones se llenan y cuáles se vacían |
| `03_ciclovias` | Compara estaciones cercanas a ciclovías nuevas de 2024 con otras que ya tenían una cerca, antes y después |
| `04_co2_evitado` | Estima el CO₂ evitado en tres escenarios y qué supuesto pesa más |

## Datos

| Datos | Fuente | ¿En el repositorio? |
|---|---|---|
| Viajes, enero de 2023 a junio de 2026 | [Datos abiertos de Ecobici](https://ecobici.cdmx.gob.mx/datos-abiertos/) | No, por su tamaño |
| Coordenadas de estaciones | [Feed GBFS de Ecobici](https://gbfs.mex.lyftbikes.com/gbfs/es/station_information.json) | Se consultan al correr el `00` |
| Infraestructura ciclista | [Datos Abiertos CDMX](https://datos.cdmx.gob.mx/dataset/infraestructura-vial-ciclista) | Sí |
| Catálogo de colonias | [Datos Abiertos CDMX](https://datos.cdmx.gob.mx/) | Sí |
| Viajes mensuales de 2018 a 2022 | Estimados a partir de las gráficas del portal de Ecobici | Sí |

## Cómo reproducirlo

Requiere Python 3.10.

1. Clona el repositorio e instala las dependencias:

   ```bash
   pip install -r requirements.txt
   ```

2. Descarga los CSV mensuales de viajes, de enero de 2023 a junio de 2026, y guárdalos en `data/raw/`.
3. Corre los notebooks en orden, del `00` al `04`. El `01` genera los archivos Parquet que usan los siguientes.

## Cómo se estimó el CO₂

```
CO₂ evitado = km en línea recta × factor de rodeo × % que sustituye auto o taxi × g de CO₂ por km
```

| Supuesto | Rango |
|---|---|
| Factor de rodeo | 1.2 a 1.4 |
| Viajes que sustituyen auto o taxi | 7 % a 20 % |
| Emisiones del auto | 116 a 231 g de CO₂ por km |

Se excluyen los viajes que empiezan y terminan en la misma estación, porque no se conoce su recorrido.

## Limitaciones

- **Los viajes anteriores a 2023 son estimados.** Sirven para ver la tendencia, no como cifras exactas.
- **La sustitución de auto viene de encuestas**, no de los datos de viajes. Es el supuesto que más mueve el resultado. Según la [Encuesta Ecobici 2023](https://ecobici.cdmx.gob.mx/wp-content/uploads/2024/10/Encuesta-ECOBICI-2023.pdf), la mayoría de los viajes reemplaza caminatas, transporte público o bici propia.
- **El CO₂ es bruto.** No descuenta los vehículos que redistribuyen bicis ni la fabricación de las bicicletas.
- **La distancia es aproximada.** Se conoce el origen y el destino de cada viaje, pero no la ruta.
- **El análisis de ciclovías solo mide retiros de Ecobici.** No considera la seguridad, las bicis particulares ni los efectos a largo plazo.
- **El balance solo incluye viajes de usuarios.** No registra la redistribución del operador ni a quien no encontró bici o lugar.
- **Los resultados describen la zona con Ecobici**, no toda la ciudad.