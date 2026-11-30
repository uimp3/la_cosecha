# ADR 0006: Importar productos de mayoreo desde la API de DistriOfertas

- Estado: Aceptada
- Fecha: 2026-11-30

## Contexto

El catálogo de mayoreo del proveedor **DistriOfertas** (`https://distriofertas.com.co/api/productos`) vive fuera de La Cosecha: ~3.026 productos repartidos en 31 páginas de 100, sin API key ni rate limit documentado, con búsqueda por término (`?q=`). Había que decidir cómo traer ese catálogo al inventario local sin romper la arquitectura existente (routers → services → models) ni el historial de ventas.

## Opciones consideradas

**Sobre la estrategia de escritura:**

- **Sincronización completa con borrado**: borrar lo local que ya no esté en el proveedor. Descartada de plano: `detalles_venta` referencia productos; borrar un producto vendido rompe el historial (y `DELETE /productos/{id}` ya lo bloquea por la misma razón).
- **Upsert sin borrado**: insertar los nuevos y completar precio/categoría de los existentes, nunca eliminar. Elegida.

**Sobre la clave de dedupe:**

- **Por `codigo` del proveedor**: el id/código externo es estable, pero `Producto` no tiene columna para él; guardarlo exigiría una migración solo para esto.
- **Por nombre normalizado** (sin tildes, minúsculas): es el mismo criterio que ya usa la importación por Excel (`_normalizar` en `importacion_service.py`), así que ambas vías de importación deduplican igual y no se pisan entre sí. Elegida.

**Sobre el mapeo de categorías (códigos de 2 letras → categorías locales):**

- **Tabla en BD**: flexible, pero exige migración, UI de administración y sincronizar datos entre entornos para algo que casi no cambia.
- **Dict en código** (`MAPA_CATEGORIAS` en `importacion_api_service.py`): pequeño, versionado en Git, revisable en PR y desplegable con el código. Los códigos desconocidos caen en una categoría **"Sin categorizar"** (creada si no existe) y quedan visibles en el resumen. Elegida; si el mapeo crece o Doña Marta necesita editarlo sin desplegar, migrar a tabla es un cambio localizado.

**Sobre la marca**: los nombres del proveedor llegan sucios como fichas de mayoreo (`"AROMA" CHOCOLATE TRADICIONAL.*500GRS CJ*50`). `Producto` **no tiene columna de marca**: en vez de inventar una migración, se limpia el nombre (se quita lo accesorio de empaque, se capitaliza) y la marca, si viene entre comillas, se antepone al nombre (`AROMA Chocolate Tradicional`). Documentado como límite conocido.

## Decisión

- Fuente: la API pública de DistriOfertas, configurable vía `DISTRIOFERTAS_URL` en settings (sin claves que guardar). El cliente HTTP es sync (`httpx.Client`) con timeout explícito de 30 s, dentro de un handler `def` como el resto de la app.
- `POST /productos/importar-api` (solo admin, misma guardia `exigir_admin`), con dos modos: `completo` (recorre páginas hasta `meta.pages`, tolerando páginas vacías) y `busqueda` (`q` obligatorio en ese modo).
- Upsert: los nuevos se insertan con precio/stock del proveedor; a los existentes (por nombre normalizado) **solo se les completa precio y categoría**, nunca stock (el conteo local manda) y nunca se eliminan.
- Errores, nada silencioso: caída o timeout → **502**; respuesta inservible (no es JSON, falta `data`, productos sin `name`/`price` válidos) → **422** con el conteo de descartados y sin guardar nada (mismo all-or-nothing que la importación por Excel). Éxito → resumen `{creados, actualizados, descartados, total_recibidos}`.
- Precio: se guarda `price` (entero en COP). Como las ventas congelan el precio en el momento de la transacción (ADR 0003), actualizarlo aquí solo afecta ventas nuevas: los históricos quedan intactos.
- Los tests usan `httpx.MockTransport`: la suite nunca toca la red real.

## Consecuencias

- Positivas: el catálogo se repone en ~40 s (31 páginas) sin tipear a mano; idempotente (correrlo dos veces no duplica); el historial de ventas queda a salvo por diseño; errores del proveedor con códigos HTTP claros y mensajes en español.
- Negativas: sin columna de marca, la marca vive dentro del nombre; el dedupe por nombre normalizado crea dos productos si el proveedor escribe el mismo artículo con nombres distintos (se corrige a mano, como hoy); un producto cuyo nombre cambie en el proveedor se duplica en vez de actualizarse (el upsert no borra el viejo).
- Neutras: el dict de categorías es provisional y conocido incompleto — la categoría "Sin categorizar" hace visibles los códigos que falten para completar el mapeo.
