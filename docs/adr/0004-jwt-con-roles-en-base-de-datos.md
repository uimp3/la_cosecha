# ADR 0004: Autenticación con JWT de acceso y roles validados contra la base de datos

- Estado: Aceptada
- Fecha: 2026-11-29

## Contexto

La API tiene dos roles (`admin` y `vendedor`, restringidos por un `CheckConstraint` en `app/models/usuario_model.py`). Cada venta debe atribuirse a la vendedora que la registró, y las rutas de administración (productos, usuarios, importación) deben estar reservadas al admin. Había que elegir cómo portar la identidad en cada request y dónde vive la autorización.

## Opciones consideradas

- **JWT sin estado** (solo `sub` + `exp`): simple y fácil de escalar; pero si el token no se revalida, un usuario desactivado sigue operando hasta que expire.
- **JWT con el rol dentro del payload**: evita una consulta por request, pero el rol queda congelado 60 minutos; degradar a alguien no surte efecto hasta que expire su token.
- **Sesiones en servidor / cookies**: control total, pero requiere almacenamiento compartido y complica el despliegue y el front estático.

## Decisión

**JWT firmado con HS256** (PyJWT) que lleva solo `sub` (id de usuario) y `exp` (60 min por defecto, `app/config/settings.py`). En cada request, `obtener_usuario_actual` (`app/seguridad/dependencias.py`) valida firma y expiración y **carga el usuario real desde la base**, rechazando el request si no existe o si `activo` es `False`. El rol **no viaja en el token**: la autorización es `exigir_admin`, que compara `usuario.rol` leído de la base.

## Consecuencias

- Positivas: desactivar un usuario o cambiar su rol surte efecto en el siguiente request; el token es pequeño y el mismo mecanismo sirve para el front estático (header `Authorization: Bearer`).
- Negativas: una consulta a la base por request (aceptable a esta escala); revocar un token individual antes de su expiración requeriría una lista de bloqueo que no existe.
- Neutras: HS256 es simétrico; con un solo servicio es suficiente y evita gestión de pares de llaves.
