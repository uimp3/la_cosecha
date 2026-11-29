# 🌾 La Cosecha · API de inventario y ventas

[![CI](https://github.com/uimp3/la_cosecha/actions/workflows/ci.yml/badge.svg)](https://github.com/uimp3/la_cosecha/actions/workflows/ci.yml)
 
Backend de la tienda de Doña Marta en Zipaquirá: inventario, ventas con control de stock, usuarios con roles y carga del inventario desde Excel.
 
Proyecto final del Módulo 4 · Python Backend Developer · [Dev Senior Code](https://devseniorcode.com).
 
## Demo en vivo
 
| Parte | Enlace |
|---|---|
| Backend (API y documentación interactiva) | https://la-cosecha.onrender.com/docs |
| Frontend (tienda) | https://tienda-la-cosecha.onrender.com/ |
 
> **Recomendación:** entra primero al backend. Así la API ya está despierta cuando abras la tienda.
>
> **Ten paciencia la primera vez:** tanto el backend como el frontend están en el plan gratuito de Render, por lo que pueden tardar unos 30 segundos en cargar la primera vez. Después responden con normalidad.
 
## Qué resuelve
 
| Dolor de la tienda | Cómo lo resuelve la API |
|---|---|
| "Vendo algo que ya no tengo" | La venta valida y descuenta el stock en una sola transacción |
| "No sé quién hizo cada venta" | Cada venta guarda a la vendedora, tomada del token |
| "Me cambiaron los precios" | Solo el rol `admin` modifica productos |
| "Sumar me da errores" | El backend calcula subtotales y total con los precios guardados |
| "Todo está en un Excel" | `POST /productos/importar` carga el inventario desde `.xlsx` |
 
## Tecnologías
 
FastAPI · SQLAlchemy 2 · PostgreSQL · Pydantic v2 · JWT (PyJWT) · Argon2 (pwdlib) · openpyxl · slowapi (rate limiting)
 
## Endpoints principales
 
| Método y ruta | Qué hace | Quién |
|---|---|---|
| `POST /auth/login` | Iniciar sesión y recibir el token | Todos |
| `GET /auth/yo` | Ver quién tiene la sesión | Con sesión |
| `GET /productos/` | Listar inventario (paginado: `skip`/`limit`) | Con sesión |
| `POST /productos/` · `PUT` · `DELETE` | Gestionar productos | Admin |
| `POST /productos/importar` | Cargar inventario desde Excel | Admin |
| `GET /categorias/` | Listar categorías (paginado: `skip`/`limit`) | Con sesión |
| `POST /ventas/` | Registrar una venta | Con sesión |
| `GET /ventas/?fecha=AAAA-MM-DD` | Ventas del día (admin: todas · vendedor: las suyas), paginado | Con sesión |
| `GET /usuarios/` · `POST /usuarios/` | Gestionar el equipo (listado paginado) | Admin |
 
La documentación interactiva completa está en [`/docs`](https://la-cosecha.onrender.com/docs).
 
## Paginación

Los listados (`GET /productos/`, `GET /ventas/`, `GET /categorias/`, `GET /usuarios/`) devuelven un sobre paginado:

```json
{
  "total": 120,      // registros que cumplen el filtro, sin paginar
  "skip": 0,         // registros omitidos desde el inicio (por defecto 0)
  "limit": 50,       // máximo de registros por página (por defecto 50)
  "items": [ ... ]   // registros de esta página
}
```

- `skip` acepta valores desde `0`; `limit` va de `1` a `100` (fuera de ese rango responde `422`).
- El sobre es un schema genérico `Pagina[T]` (`app/schemas/paginacion_schema.py`), así que en `/docs` cada endpoint muestra su respuesta ya especializada (p. ej. `Pagina[ProductoRespuesta]`), documentada automáticamente en OpenAPI.
 
## Rate limiting

`POST /auth/login` está protegido contra fuerza bruta con [slowapi](https://slowapi.readthedocs.io/): **5 intentos por minuto por IP** (configurable con `LOGIN_RATE_LIMIT`, p. ej. `5/minute`).

| Decisión | Valor | Por qué |
|---|---|---|
| Endpoint | solo `POST /auth/login` | Es el único endpoint público que consume credenciales: la puerta natural de un ataque de diccionario. Limitar rutas de lectura castigaría el uso legítimo del front sin ganar seguridad. |
| Límite | 5 intentos | Tolerante con las equivocaciones de una vendedora escribiendo su contraseña; a partir del 6.º intento en un minuto hay que esperar, y un ataque en línea queda reducido a ~300 intentos/hora/IP. |
| Ventana | 1 minuto | Un bloqueo largo (por hora o por día) permite a alguien dejar sin servicio el login de la tienda con solo enviar peticiones (denegación con candado). Con un minuto el abuso se corta sin encadenar bloqueos. |
| Llave | IP del cliente | Es lo que hay disponible sin sesión. Detrás del proxy de Render la IP real llega en `X-Forwarded-For`: se usa la primera IP **válida** del header (validada con `ipaddress.ip_address()`), y un header vacío o con basura cae a la IP directa. El costo: quien mienta con ese header puede rotar IPs para saltarse su propio límite; la ventana sigue aplicando por cada IP que invente. |
| Storage | memoria del proceso (`memory://`) | Suficiente para la API en un solo worker (Render hoy). **Atención al escalar:** en multi-worker o multi-instancia cada proceso contaría por su lado y el límite real sería `n × 5` por minuto; en ese punto hay que migrar el storage a un Redis compartido (`storage_uri="redis://..."` del limiter). |

El storage `memory://` vive dentro del proceso (suficiente para el despliegue actual en un solo worker). Si algún día la API corre en varios workers o instancias, el límite deja de ser exacto y hay que migrar el storage a Redis compartido.

Al exceder el límite la API responde `429` con un JSON `{"detail": "..."}` — el mismo formato del resto de errores — y el header `Retry-After`.
 
## Estructura del repositorio
 
```
la_cosecha/
├── app/               # API (FastAPI)
├── front/             # Frontend de la tienda (sitio estático)
├── .env.example       # Plantilla de variables de entorno
├── .python-version
└── requirements.txt
```
 
## Arquitectura

Flujo de una petición: los routers exponen los endpoints y validan la entrada con los schemas, los services concentran la lógica de negocio, y los models (SQLAlchemy) hablan con PostgreSQL.

```mermaid
flowchart LR
    C[Cliente / front] --> R[Routers<br/>app/routers]
    R --> S[Services<br/>app/services]
    S --> M[Models<br/>app/models]
    M --> DB[(PostgreSQL)]
    SEC[Seguridad<br/>JWT + roles] --> R
    SCH[Schemas<br/>Pydantic] --> R
```

### Decisiones de arquitectura (ADRs)

Cada decisión relevante del código está documentada en [`docs/adr/`](docs/adr/) con el formato ligero contexto → opciones → decisión → consecuencias:

| ADR | Decisión | Archivo |
|---|---|---|
| [ADR 0001](docs/adr/0001-argon2-para-hashear-contrasenas.md) | Argon2id (vía `pwdlib`) para hashear contraseñas, en vez de bcrypt | `docs/adr/0001` |
| [ADR 0002](docs/adr/0002-descuento-de-stock-en-transaccion-unica.md) | Validar y descontar el stock en una sola transacción con `FOR UPDATE` | `docs/adr/0002` |
| [ADR 0003](docs/adr/0003-totales-calculados-en-el-backend.md) | Subtotales y total calculados en el backend, nunca en el cliente | `docs/adr/0003` |
| [ADR 0004](docs/adr/0004-jwt-con-roles-en-base-de-datos.md) | JWT con `sub` y `exp`; el rol se valida contra la base de datos | `docs/adr/0004` |
| [ADR 0005](docs/adr/0005-guardia-de-seguridad-en-conftest-y-perfil-tests-de-docker-compose.md) | Base de pruebas aislada: guardia en `conftest.py` y perfil `tests` de docker-compose | `docs/adr/0005` |

## Correr el proyecto en local
 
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
 
## En producción
 
- API: Render (Web Service) · arranque con `fastapi run app/main.py --port $PORT`
- Base de datos: Neon (PostgreSQL)
- Front: Render (Static Site) desde la carpeta `front`
## Créditos
 
Este proyecto parte del proyecto base y del README original de **Ana Alvarado**, Educadora Tech & Desarrolladora Full Stack e instructora de Dev Senior Code ([LinkedIn](https://linkedin.com/in/ana-alvarado-instructora-full-stack)).
 
- Proyecto base y README original: © 2026 Ana Alvarado.
- Desarrollo, adaptación y despliegue: Edwin Danilo Muñoz Tulcan.

---

## Docker

### Levantar API + PostgreSQL

`ash
docker compose up --build
`

- API en http://localhost:8000 (documentación interactiva: http://localhost:8000/docs)
- DB en 5432 con volumen persistente datos_db
- La API espera a que la db esté sana (healthcheck + depends_on: condition: service_healthy)

Variables: copia .env.example a .env para personalizarlas (SECRET_KEY, credenciales
del admin, etc.). Si no existe .env, se usan los valores por defecto del compose.

### Correr la suite de tests contra el compose

La suite (	ests/conftest.py) apunta a la_cosecha_test en localhost:5434.
El compose incluye un servicio 	estdb con ese mapeo, bajo el perfil 	ests:

`ash
# Si ya existe un contenedor standalone llamado la_cosecha_test, deténlo:
docker stop la_cosecha_test

# Arranca la base de pruebas del compose y corre los tests localmente:
docker compose --profile tests up -d testdb
python -m pytest
`

La API misma no se toca: los tests usan su propia base, nunca datos_db.
