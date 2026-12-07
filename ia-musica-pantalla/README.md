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
- ¿De dónde salen los datos de entrenamiento (música etiquetada por motivo, capturas de pantalla)?
- Si el DM elige qué mapa mostrar, el lugar podría salir del propio mapa (nombre o etiqueta) y el modelo de imagen quedaría como respaldo. ¿Cómo se cargan los mapas?
- ¿Lista de lugares? ¿Y qué hacer si la imagen no se reconoce? (propuesta: quedarse en el último lugar conocido)
- ¿Qué soundfont usamos? General MIDI no trae laúd, pero un soundfont propio puede asignarlo a un programa.
- Propuesta: dividirlo en **dos modelos pequeños**: pantalla → etiqueta de lugar, y (motivo + lugar + compases) → notas. Así el modelo de música no ve píxeles y puede entrenarse sin capturas.

## Decisiones
- **Varios instrumentos** por escena (p. ej. violín de folk, flauta y laúd → tambores de guerra). Formato **MIDI**: cada canal lleva su instrumento (Program Change). Hay 16 canales y el canal 10 es percusión.
- **Transiciones compuestas por la IA.** Al cambiar el motivo a mano, el programa **pregunta qué tan rápido** se quiere el cambio, medido en compases (ya / rápido / lento). Si el cambio llega por la pantalla, se usa una velocidad por defecto sin preguntar. La IA compone el paso de una música a otra en ese tiempo.
- **Dos pantallas:**
  - **Pantalla del DM:** panel de control (pestaña de motivo, velocidad de transición, estado).
  - **Pantalla de los jugadores:** solo el mapa; ponen encima las figuritas físicas. La captura se toma de la imagen que se envía a esa pantalla (no con cámara), así que las figuritas no estorban.
- **Formato lo más ligero posible:** la IA escribe tokens compactos (instrumento, nota, duración) y el reproductor los convierte en eventos MIDI en directo. No hace falta escribir archivos .mid.
- **La pantalla y el motivo van por separado.** El motivo se elige a mano y manda (la pantalla puede fallar o estar desactualizada). La pantalla solo indica **el lugar**: pasto, muelle, mercado, mazmorra…

