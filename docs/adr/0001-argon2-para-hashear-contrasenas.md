# ADR 0001: Usar Argon2id para hashear contraseñas

- Estado: Aceptada
- Fecha: 2026-11-29

## Contexto

Las contraseñas de los usuarios (`app/models/usuario_model.py`, columna `contrasena_hash`) se guardan hasheadas. Había que elegir un algoritmo de hashing resistente a ataques fuera de línea: bcrypt, PBKDF2 o Argon2.

## Opciones consideradas

- **bcrypt**: el estándar histórico, muy probado, pero sensible a ataques con GPU/ASIC y con el conocido límite de 72 bytes.
- **PBKDF2**: solo CPU, requeriría iteraciones muy altas para defenderse de GPUs.
- **Argon2id**: ganador de la Password Hashing Competition; memoria difícil (costo de memoria) además de costo de tiempo, lo que encarece los ataques con GPU.

## Decisión

Usar **Argon2id** a través de `pwdlib[argon2]` con `PasswordHash.recommended()` (`app/seguridad/contrasenas.py`), que delega el hash y la verificación al algoritmo recomendado por la librería. La verificación queda aislada en `hashear()` y `verificar()`, sin lógica de seguridad dispersa por el resto del código.

## Consecuencias

- Positivas: resistencia de última generación a ataques de GPU; el costo de memoria/tiempo es gestionado por la librería y sus parámetros viven dentro del hash, así que subir los parámetros no rompe los hashes existentes.
- Negativas: Argon2 usa más memoria que bcrypt, un costo irrelevante a esta escala; añade la dependencia `pwdlib[argon2]`.
- Neutras: si `recommended()` cambia de algoritmo en el futuro, los hashes viejos siguen verificándose porque incluyen sus propios parámetros.
