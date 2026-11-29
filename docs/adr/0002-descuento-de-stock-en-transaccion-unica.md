# ADR 0002: Validar y descontar el stock en una sola transacción con bloqueo de fila

- Estado: Aceptada
- Fecha: 2026-11-29

## Contexto

Al registrar una venta (`app/services/venta_service.py::registrar_venta`) hay que verificar que hay stock suficiente y descontarlo. Si la validación y el descuento ocurren en pasos separados, dos ventas concurrentes pueden pasar la validación a la vez y vender el mismo stock (condición de carrera).

## Opciones consideradas

- **Validar y luego actualizar** (check-then-act): simple, pero con dos ventas simultáneas ambas leen el stock viejo y el inventario queda negativo.
- **Bloqueo pesimista de fila** (`SELECT ... FOR UPDATE`): la primera transacción en tocar el producto bloquea a la segunda hasta hacer commit.
- **Bloqueo optimista** (columna de versión con reintentos): evita locks, pero complica el código con reintentos.

## Decisión

Una **única transacción con bloqueo pesimista**: `db.get(Producto, id, with_for_update=True)` bloquea la fila del producto, se valida el stock, se descuenta, se crean los `DetalleVenta` y se calcula el total, todo dentro de la misma transacción que termina en un solo `db.commit()`. Cualquier `ErrorDeNegocio` provoca `db.rollback()` y nada se escribe parcialmente.

## Consecuencias

- Positivas: imposible vender stock inexistente; la venta es atómica (o se registra completa, o no se registra).
- Negativas: los productos muy vendidos serializan las ventas entre sí (lock breve, aceptable para una tienda pequeña).
- Neutras: los detalles se ordenan por `producto_id` antes de bloquear para evitar deadlocks entre ventas que comparten productos.
