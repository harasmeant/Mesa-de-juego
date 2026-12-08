# IA local: música generada según lo que se ve en pantalla

**Fecha de inicio:** 2026-12-07

## Objetivo
Entrenar una IA **local** que genere y reproduzca música automáticamente
según lo que aparece en la pantalla.

## Ideas del autor
**Uso:** música de fondo para partidas de D&D.

**Funcionamiento:**
- En una pestaña se elige el **motivo** de una lista: compras, combate, chill, triste, tenso…
- La IA la **escribimos nosotros** y se **entrena en casa** (local).
- Entradas de la IA:
  1. unos **compases** previos (semilla / contexto),
  2. la **imagen de la pantalla** que ven los jugadores,
  3. el **motivo** elegido.
- Salida: la IA va **escribiendo partitura** de forma continua.
- **Otro programa, sin IA** (reproductor normal), toca la partitura a medida que la IA la entrega. La IA solo compone.
- Va en **bucle**: cada vuelta cambia un poco, nunca suena igual.
- Si la pantalla cambia (p. ej. de mercado a pelea con el jefe), **la música cambia sola**.

**Esquema:**
```
pantalla ─┐
motivo  ──┼─> IA (genera compases) ──> partitura ──> reproductor (sin IA) ──> audio
compases ─┘        ^                                    │
                   └──── últimos compases generados ────┘
```

## Preguntas abiertas
- ¿De dónde salen los datos de entrenamiento (música etiquetada por motivo y lugar)?
- ¿Lista de lugares?
- ¿Qué soundfont usamos? General MIDI no trae laúd, pero un soundfont propio puede asignarlo a un programa.

## Decisiones
- **Varios instrumentos** por escena (p. ej. violín de folk, flauta y laúd → tambores de guerra). Formato **MIDI**: cada canal lleva su instrumento (Program Change). Hay 16 canales y el canal 10 es percusión.
- **Transiciones compuestas por la IA.** Al cambiar el motivo a mano, el programa **pregunta qué tan rápido** se quiere el cambio, medido en compases (ya / rápido / lento). Si el cambio llega por la pantalla, se usa una velocidad por defecto sin preguntar. La IA compone el paso de una música a otra en ese tiempo.
- **Dos pantallas:**
  - **Pantalla del DM:** panel de control (pestaña de motivo, velocidad de transición, estado).
  - **Pantalla de los jugadores:** solo el mapa; ponen encima las figuritas físicas. La captura se toma de la imagen que se envía a esa pantalla (no con cámara), así que las figuritas no estorban.
- **Formato: cuadrícula por compás.** Cada compás es un bloque fijo: por instrumento, 16 casillas (semicorcheas) con nota o silencio. El reproductor la convierte en eventos MIDI en directo; no hace falta escribir archivos .mid. Los tresillos y el rubato no caben: para música de fondo da igual (si hiciera falta, cuadrícula más fina).
- **Generación por bloques ("block diffusion").** Entre compases se avanza en orden: cada compás nuevo mira los anteriores. Dentro de cada compás, el bloque entero se genera por difusión, rellenando casillas tapadas en varias pasadas. Elegido sobre el método nota a nota (tipo GPT) porque:
  - **Transiciones:** se fija el último compás de la música vieja y el primero de la nueva, y la IA rellena los compases del medio.
  - **Variaciones del bucle:** se tapa un 20–30 % del compás anterior y la IA rehace esa parte; cuánto se tapa decide cuánto cambia.
  - **Instrumentos a la vez:** todas las voces del compás se generan juntas y se tienen en cuenta entre sí.
  - Contra: hay menos material y ejemplos que para el método nota a nota.
- **La pantalla y el motivo van por separado.** El motivo se elige a mano y manda (la pantalla puede fallar o estar desactualizada). La pantalla solo indica **el lugar**: pasto, muelle, mercado, mazmorra…
- **El lugar se etiqueta al cargar el fondo, no en directo.** Cuando se añade un fondo en `mesa.py`, un modelo gratuito y ya entrenado (CLIP, local) lo compara con la lista de lugares y propone una etiqueta, que se guarda en `proyecto.json`. El DM puede corregirla. Si la confianza es baja, queda "desconocido" y la música sigue en el último lugar conocido.
  - Por eso no se entrena ningún modelo de imagen ni se captura la pantalla de los jugadores: durante la partida, la escena activa ya trae su etiqueta.
  - Solo se entrena el modelo de música: (motivo + lugar + compases) → notas, con música etiquetada y sin capturas.
  - CLIP es opcional (pesa: `torch` + `open_clip`/`transformers`); sin él, el DM pone la etiqueta a mano.
