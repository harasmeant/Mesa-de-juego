# Pieles de los dados

Cada archivo `.json` de esta carpeta es una piel. Sale en la lista **Mis dados**: la del panel Dados del máster
y la de la app del jugador. Cada jugador elige la suya y todos ven sus dados con ella.

Para hacer una nueva:

1. Copia `_plantilla.json` y ponle de nombre el de tu piel (`Mi dado.json`, sin `_` delante).
2. Cambia los colores (`#rrggbb`). Los campos que empiezan por `_` son solo ayuda y se ignoran.
3. Vuelve a abrir la app.

| Campo | Qué es |
|---|---|
| `nombre` | Nombre en la lista |
| `relleno` | Color de la cara |
| `relleno2` | Dado normal: segundo color para un degradado de arriba a abajo. Bala: color de la punta. Vacío = liso |
| `borde` | Color del canto |
| `numero` | Color del número |
| `grosor` | Grosor del canto, de 0 a 6 |
| `forma` | Vacío = el dado de siempre · `"prisma"` = prisma de 6 caras que rueda sobre su eje · `"bala"` = el prisma con punta |

Si un color no se entiende, la piel no sale en la lista. La piel viaja con la tirada, así que los demás
ven tus dados aunque no tengan tu archivo.
