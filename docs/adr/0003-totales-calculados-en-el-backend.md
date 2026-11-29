# ADR 0003: Calcular subtotales y total en el backend, nunca en el cliente

- Estado: Aceptada
- Fecha: 2026-11-29

## Contexto

El total de una venta puede calcularse en el cliente (front) y enviarse ya sumado, o calcularse en el backend. El front es código no confiable: cualquiera puede modificarlo o llamar a la API directamente con un total falso.

## Opciones consideradas

- **El cliente envía el total**: ahorra cómputo en el servidor, pero cualquier cliente malintencionado registra ventas con el precio que quiera.
- **El backend recalcula todo**: el cliente solo envía `{producto_id, cantidad}` y el backend aplica los precios guardados en la base.

## Decisión

**El backend calcula todo.** `VentaCrear` solo acepta `producto_id` y `cantidad` por línea (`app/schemas/venta_schema.py`). En `registrar_venta` el precio unitario se toma del `Producto` bloqueado en la transacción (`producto.precio`), se guarda tanto en `DetalleVenta.precio_unitario` como en el `subtotal`, y el `Venta.total` es la suma de esos subtotales calculados en el servidor. El front nunca envía precios ni totales.

## Consecuencias

- Positivas: los totales son correctos por construcción y auditables (quedan congelados en el momento de la venta, aunque el precio cambie después); imposible registrar precios falsos.
- Negativas: un cambio de precio a mitad de venta no se refleja en la misma venta (comportamiento deseado aquí).
- Neutras: el front puede mostrar un preview del total, pero es solo informativo y no participa en el cálculo.
