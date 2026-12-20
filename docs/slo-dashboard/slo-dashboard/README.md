# Dashboard de SLOs de Instana

Tabla de disponibilidad (SLOs) con filtro de período, actualización automática y filtros por nombre, tipo de entidad, tipo de indicador y estado.

El token de Instana vive solo en el servidor (`.env`); el navegador nunca lo ve.

## Uso (Windows)

1. `pip install -r requirements.txt`
2. Copia `.env.example` a `.env` y pon tu token (permiso: *Configuration of service level objectives*).
3. `python server.py`
4. Abre http://127.0.0.1:8080

## Personalizar (`config.json`)

- `include_names`: solo trae SLOs cuyo nombre contenga alguno de estos textos. Vacío = todos. Ejemplo: `["A1_Uptime_Plataforma_digital"]`.
- `exclude_names`: oculta SLOs de prueba.
- `aliases`: nombres amigables para SLOs, tipos de entidad, indicadores y estados.
- `report_cache_seconds`: caché del servidor, protege el límite de 5.000 llamadas/hora de Instana.

## Notas

- Vistas: **Estado actual** pide a Instana el último estado de cada SLO (ventana propia) y se actualiza solo; **Histórico** consulta una sola vez un rango (`from`/`to` de `/api/slo/report/{id}`) y no se actualiza solo.
- No tiene autenticación propia. Por defecto solo escucha en 127.0.0.1; si lo publicas en una red, ponle un proxy con login.
