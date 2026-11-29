# ADR 0005: Base de pruebas aislada: guardia en conftest + perfil `tests` en docker-compose

- Estado: Aceptada
- Fecha: 2026-11-29

## Contexto

La suite de tests corre contra una base PostgreSQL real (no SQLite ni mocks), así que un error de configuración podría borrar o ensuciar los datos de la tienda (`la_cosecha`) en vez de los de prueba. Los tests además necesitan su propia base arrancable sin pasos manuales.

## Opciones consideradas

- **SQLite en memoria para tests**: rápida, pero el SQL difiere del de producción (bloqueos `FOR UPDATE`, tipos, transacciones) y los tests no probarían el comportamiento real.
- **PostgreSQL real con guardias de seguridad**: tests fieles al comportamiento, a cambio de necesitar un contenedor.
- **Borrar la base en cada fixture sin verificar a cuál se conecta**: simple, pero un solo `DATABASE_URL` mal puesto destruye producción.

## Decisión

Dos mecanismos complementarios:

1. **Guardia en `tests/conftest.py`**: las variables de entorno se fijan **antes de importar** cualquier módulo de `app` (porque `app.config.settings` se evalúa al importar). Si `DATABASE_URL` apuntara a otra base, gana la de pruebas. El fixture `engine` comprueba con `SELECT current_database()` que está conectado a `la_cosecha_test`; si no, la suite **aborta** ("PELIGRO: ...") en vez de ejecutarse contra la base equivocada.
2. **Perfil `tests` en `docker-compose.yml`**: el servicio `testdb` (Postgres en el puerto 5434, base `la_cosecha_test`) solo arranca con `docker compose --profile tests up -d testdb`, de modo que la base de pruebas nunca interfiere con la base ni la API normales. En CI, el workflow de GitHub Actions provee el mismo Postgres como service container en 5434.

## Consecuencias

- Positivas: es imposible que los tests toquen datos reales; la limpieza por test es un `DELETE` de todas las tablas sobre una base desechable.
- Negativas: la suite requiere un Postgres disponible (docker local o el service container de CI); falla con un mensaje accionable si no lo hay.
- Neutras: el puerto 5434 evita chocar con la db de desarrollo en 5432.
