# 🌾 La Cosecha · API de inventario y ventas

[![CI](https://github.com/uimp3/la_cosecha/actions/workflows/ci.yml/badge.svg)](https://github.com/uimp3/la_cosecha/actions/workflows/ci.yml)

Sistema backend para la gestión de inventario y ventas, desarrollado con **FastAPI** y **PostgreSQL**. Implementa control de existencias, gestión de usuarios con roles, autenticación por token, validaciones de entrada y mecanismos de consistencia de datos para las operaciones que modifican el inventario.

El contexto funcional es una tienda de abarrotes (La Cosecha, en Zipaquirá): el sistema digitaliza su inventario, sus ventas diarias y la carga de existencias desde Excel. Ese caso de uso concreto guio las decisiones de diseño que están documentadas en este repositorio.

## Demo en vivo

| Parte | Enlace |
|---|---|
| Backend (API y documentación interactiva) | https://la-cosecha.onrender.com/docs |
| Frontend (tienda) | https://tienda-la-cosecha.onrender.com/ |

> **Recomendación:** entra primero al backend. Así la API ya está despierta cuando abras la tienda.
>
> **Ten paciencia la primera vez:** tanto el backend como el frontend están en el plan gratuito de Render, por lo que pueden tardar unos 30 segundos en cargar la primera vez. Después responden con normalidad.

## Funcionalidades principales

| Problema funcional | Solución de la API |
|---|---|
| Se vende producto que ya no existe en bodega | La venta valida y descuenta el stock en una sola transacción con bloqueo de fila (`FOR UPDATE`); si una línea falla, no se guarda nada |
| No hay trazabilidad de quién registró cada venta | Cada venta guarda al vendedor, tomado del token de sesión |
| Cualquiera puede modificar precios o eliminar productos | Autorización por roles: solo `admin` modifica productos e importa inventario |
| Totales inconsistentes entre cliente y servidor | El backend calcula subtotales y total con los precios guardados al momento de la venta, nunca el cliente |
| El inventario vive en hojas de cálculo | `POST /productos/importar` carga el inventario desde `.xlsx` con validación all-or-nothing (un solo error descarta todo el archivo) |
| Reponer mayoreo es tipear a mano | `POST /productos/importar-api` importa el catálogo de mayoreo de DistriOfertas (completo o por término de búsqueda) con upsert: crea nuevos, completa precios y categorías, nunca borra |
| Abuso del endpoint de autenticación | Rate limiting en `POST /auth/login`: 5 intentos por minuto por IP, con respuesta `429` y `Retry-After` |
| Listados sin control de volumen | Paginación en los cuatro listados con límite máximo de página |

## Tecnologías

FastAPI · SQLAlchemy 2 · PostgreSQL · Pydantic v2 · JWT (PyJWT) · Argon2 (pwdlib) · openpyxl · slowapi (rate limiting) · Docker / Docker Compose · pytest · GitHub Actions · Ruff

## Arquitectura

El código sigue una separación en tres capas: los **routers** exponen los endpoints y validan la entrada con los schemas; los **services** concentran la lógica de negocio (transacciones, reglas de stock, cálculo de totales); los **models** (SQLAlchemy) mapean y acceden a PostgreSQL.

```mermaid
flowchart LR
    C[Cliente / front] --> R[Routers<br/>app/routers]
    R --> S[Services<br/>app/services]
    S --> M[Models<br/>app/models]
    M --> DB[(PostgreSQL)]
    SEC[Seguridad<br/>JWT + roles] --> R
    SCH[Schemas<br/>Pydantic] --> R
```

Estructura del repositorio:

```
la_cosecha/
├── app/               # API (FastAPI): routers, services, models, schemas, seguridad
├── tests/             # Suite de pruebas (pytest) contra PostgreSQL real
├── docs/adr/          # Decisiones de arquitectura (ADRs)
├── front/             # Frontend de la tienda (sitio estático)
├── Dockerfile         # Imagen multi-stage de la API
├── docker-compose.yml # API + PostgreSQL (+ base de pruebas bajo perfil)
├── .env.example       # Plantilla de variables de entorno
└── requirements.txt
```

## Calidad y seguridad

Estos mecanismos no son adorno: cada uno responde a un riesgo concreto del sistema.

| Mecanismo | Qué resuelve |
|---|---|
| **Suite de pruebas** (53 tests, cobertura 90.70% en la última ejecución verificada, umbral mínimo 70% en `pyproject.toml`) | Verifica contra PostgreSQL real el comportamiento más delicado: la atomicidad de la venta (rollback completo si una línea falla), el límite de stock, la importación all-or-nothing y los permisos por rol. Una guardia de seguridad en `tests/conftest.py` consulta `current_database()` antes de correr los tests: si la base conectada no es `la_cosecha_test`, la suite aborta con error antes de ejecutar cualquier test |
| **Integración continua** (GitHub Actions) | El workflow corre en cada push a `main` y en cada PR dirigido a `main`: lint con Ruff y la suite completa contra un PostgreSQL efímero; `main` está protegida por ruleset: nada entra sin PR y sin el check en verde |
| **Linting con Ruff** | Estilo y errores estáticos uniformes en `app/`, parte del mismo pipeline de CI |
| **Autenticación JWT + roles** | Sesiones sin estado con `sub`/`exp`; el rol se valida contra la base en cada operación sensible, no en el token |
| **Hashing Argon2id** | Almacenamiento de contraseñas con Argon2id, un algoritmo de hashing de contraseñas resistente por diseño: su uso intensivo de memoria encarece los ataques de fuerza bruta con GPU |
| **Transacciones en operaciones de inventario** | La venta y el descuento de stock ocurren en una única transacción, lo que evita confirmar parcialmente la operación: no puede quedar una venta registrada sin su descuento de stock (ni al revés) |
| **Rate limiting en login** | Reduce un ataque de diccionario a ~300 intentos/hora/IP; la IP se toma de `X-Forwarded-For` validada con `ipaddress` detrás del proxy |
| **Paginación** (`Pagina[T]`, `skip`/`limit` 1–100) | Cota el volumen de cualquier listado; fuera de rango responde `422` |
| **Docker / Docker Compose** | Entorno reproducible en un comando, con base de datos efímera para pruebas y usuario sin privilegios en la imagen |

## Endpoints principales

| Método y ruta | Qué hace | Quién |
|---|---|---|
| `POST /auth/login` | Iniciar sesión y recibir el token | Todos |
| `GET /auth/yo` | Ver quién tiene la sesión | Con sesión |
| `GET /productos/` | Listar inventario (paginado: `skip`/`limit`) | Con sesión |
| `POST /productos/` · `PUT` · `DELETE` | Gestionar productos | Admin |
| `POST /productos/importar` | Cargar inventario desde Excel | Admin |
| `POST /productos/importar-api` | Importar productos de mayoreo desde la API de DistriOfertas (`{"modo": "completo"}` o `{"modo": "busqueda", "q": "arroz"}`) | Admin |
| `GET /categorias/` | Listar categorías (paginado: `skip`/`limit`) | Con sesión |
| `POST /ventas/` | Registrar una venta | Con sesión |
| `GET /ventas/?fecha=AAAA-MM-DD` | Ventas del día (admin: todas · vendedor: las suyas), paginado | Con sesión |
| `GET /usuarios/` · `POST /usuarios/` | Gestionar el equipo (listado paginado) | Admin |

La documentación interactiva completa está en [`/docs`](https://la-cosecha.onrender.com/docs).

### Paginación

Los listados devuelven un sobre paginado:

```json
{
  "total": 120,
  "skip": 0,
  "limit": 50,
  "items": [ ... ]
}
```

- `total` cuenta los registros que cumplen el filtro, sin paginar; `skip` omite desde el inicio (por defecto 0); `limit` va de `1` a `100` (por defecto 50, fuera de rango responde `422`).
- El sobre es un schema genérico `Pagina[T]` (`app/schemas/paginacion_schema.py`), así que en `/docs` cada endpoint muestra su respuesta ya especializada (p. ej. `Pagina[ProductoRespuesta]`), documentada automáticamente en OpenAPI.

### Rate limiting

`POST /auth/login` está protegido contra fuerza bruta con [slowapi](https://slowapi.readthedocs.io/): **5 intentos por minuto por IP** (configurable con `LOGIN_RATE_LIMIT`, p. ej. `5/minute`).

| Decisión | Valor | Por qué |
|---|---|---|
| Endpoint | solo `POST /auth/login` | Es el único endpoint público que consume credenciales: la puerta natural de un ataque de diccionario. Limitar rutas de lectura castigaría el uso legítimo del front sin ganar seguridad. |
| Límite | 5 intentos | Tolerante con las equivocaciones de una persona escribiendo su contraseña; a partir del 6.º intento en un minuto hay que esperar, y un ataque en línea queda reducido a ~300 intentos/hora/IP. |
| Ventana | 1 minuto | Un bloqueo largo (por hora o por día) permite a alguien dejar sin servicio el login con solo enviar peticiones (denegación con candado). Con un minuto el abuso se corta sin encadenar bloqueos. |
| Llave | IP del cliente | Es lo que hay disponible sin sesión. Detrás del proxy de Render la IP real llega en `X-Forwarded-For`: se usa la primera IP **válida** del header (validada con `ipaddress.ip_address()`), y un header vacío o con basura cae a la IP directa. El costo: quien mienta con ese header puede rotar IPs para saltarse su propio límite; la ventana sigue aplicando por cada IP que invente. |
| Storage | memoria del proceso (`memory://`) | Suficiente para la API en un solo worker (Render hoy). **Atención al escalar:** en multi-worker o multi-instancia cada proceso contaría por su lado y el límite real sería `n × 5` por minuto; en ese punto hay que migrar el storage a un Redis compartido (`storage_uri="redis://..."` del limiter). |

Al exceder el límite la API responde `429` con un JSON `{"detail": "..."}` — el mismo formato del resto de errores — y el header `Retry-After`.

## Decisiones de arquitectura (ADRs)

Cada decisión relevante del código está documentada en [`docs/adr/`](docs/adr/) con el formato ligero contexto → opciones → decisión → consecuencias:

| ADR | Decisión | Archivo |
|---|---|---|
| [ADR 0001](docs/adr/0001-argon2-para-hashear-contrasenas.md) | Argon2id (vía `pwdlib`) para hashear contraseñas, en vez de bcrypt | `docs/adr/0001` |
| [ADR 0002](docs/adr/0002-descuento-de-stock-en-transaccion-unica.md) | Validar y descontar el stock en una sola transacción con `FOR UPDATE` | `docs/adr/0002` |
| [ADR 0003](docs/adr/0003-totales-calculados-en-el-backend.md) | Subtotales y total calculados en el backend, nunca en el cliente | `docs/adr/0003` |
| [ADR 0004](docs/adr/0004-jwt-con-roles-en-base-de-datos.md) | JWT con `sub` y `exp`; el rol se valida contra la base de datos | `docs/adr/0004` |
| [ADR 0005](docs/adr/0005-guardia-de-seguridad-en-conftest-y-perfil-tests-de-docker-compose.md) | Base de pruebas aislada: guardia en `conftest.py` y perfil `tests` de docker-compose | `docs/adr/0005` |
| [ADR 0006](docs/adr/0006-importacion-desde-distriofertas.md) | Importar mayoreo desde DistriOfertas: upsert sin borrado, dedupe por nombre normalizado y mapeo de categorías en código | `docs/adr/0006` |

## Ejecución local

1. Crear la base de datos `la_cosecha` en PostgreSQL.
2. Crear y activar el entorno virtual:
```bash
# Windows
py -m venv venv
venv\Scripts\activate

# Linux / macOS
python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
```

3. Copiar `.env.example` como `.env` y llenar los valores reales.
4. Arrancar:
```bash
fastapi dev app/main.py
```

5. Abrir `http://127.0.0.1:8000/docs`.
Para el front: desde la carpeta `front`, ejecutar `py -m http.server 5500` y abrir `http://127.0.0.1:5500/`.

### Correr la suite de tests

La suite apunta a la base `la_cosecha_test` en `localhost:5434`. Con Docker Compose:

```bash
# Si ya existe un contenedor standalone llamado la_cosecha_test, deténlo:
docker stop la_cosecha_test

# Arranca la base de pruebas del compose y corre los tests localmente:
docker compose --profile tests up -d testdb
python -m pytest
```

La API misma no se toca: los tests usan su propia base, nunca los datos del servicio `db`.

## Ejecución con Docker

```bash
docker compose up --build
```

- API en http://localhost:8000 (documentación interactiva: http://localhost:8000/docs)
- DB en 5432 con volumen persistente `datos_db`
- La API espera a que la db esté sana (healthcheck + `depends_on: condition: service_healthy`)

Variables: copia `.env.example` a `.env` para personalizarlas (`SECRET_KEY`, credenciales del admin, etc.). Si no existe `.env`, se usan los valores por defecto del compose.

## Variables de entorno

| Variable | Para qué |
|---|---|
| `DATABASE_URL` | Conexión a PostgreSQL (`postgresql+psycopg://...`) |
| `SECRET_KEY` | Llave para firmar los tokens |
| `ADMIN_NOMBRE`, `ADMIN_CORREO`, `ADMIN_CONTRASENA` | Primera administradora, solo si la tabla de usuarios está vacía |
| `CORS_ORIGINS` | Lista JSON de orígenes del front permitidos |
| `ECHO_SQL` | `true` para ver el SQL en la terminal (solo desarrollo) |
| `LOGIN_RATE_LIMIT` | Límite de intentos de login por IP, formato slowapi (por defecto `5/minute`) |
| `TRUST_PROXY_HEADERS` | `true` (por defecto) para contar la IP real desde `X-Forwarded-For` detrás del proxy de Render; `false` si la API recibe peticiones directas |
| `DISTRIOFERTAS_URL` | Base de la API pública de mayoreo (por defecto `https://distriofertas.com.co/api`) |
| `DISTRIOFERTAS_TIMEOUT_SEGUNDOS` | Timeout del cliente HTTP hacia DistriOfertas (por defecto `30`) |

## Despliegue

- API: Render (Web Service) · arranque con `fastapi run app/main.py --port $PORT`
- Base de datos: Neon (PostgreSQL)
- Front: Render (Static Site) desde la carpeta `front`

## Créditos

Este proyecto parte del proyecto base y del README original de **Ana Alvarado**, Educadora Tech & Desarrolladora Full Stack e instructora de Dev Senior Code ([LinkedIn](https://linkedin.com/in/ana-alvarado-instructora-full-stack)).

- Proyecto base y README original: © 2026 Ana Alvarado.
- Desarrollo, adaptación y despliegue: Edwin Danilo Muñoz Tulcan.
