# 0016. Imágenes para compartir

Estado: Aceptada. Fecha: 08/12/2026.

## Contexto

Cuando alguien comparte la ficha de un ayuntamiento o de un aparcamiento en WhatsApp, X o LinkedIn, la vista previa salía sin imagen. Una imagen con la cifra principal hace que el enlace se entienda antes de abrirlo.

## Decisión

- La web dibuja una imagen PNG de 1200 × 630 por página, al pedirla, con Pillow (`datos/cards.py`):
  - **ayuntamiento** (`/compartir/andalucia/<código INE>.png`): el gasto por habitante del último año y lo típico en su tamaño;
  - **aparcamiento** (`/compartir/aparcamientos/<código>.png`): la curva de plazas libres de un día normal de ese día de la semana;
  - **resto de páginas** (`/compartir/web.png`): una imagen general. Esta no se dibuja: es la imagen de la web en el portfolio (dev.felixcorcoran.es), en 1200 × 630, guardada en `datos/images/web.png` (cambiada el 14/12/2026: la dibujada, solo texto, se veía vacía en LinkedIn).
- Se cachea un día (`Cache-Control: public, max-age=86400`). No se guarda nada: se genera de lo que ya hay en la base de datos.
- No se pone «plazas libres ahora» en la imagen: las redes guardan la vista previa durante días y ese número estaría mal.
- Tipografía Inter (SIL Open Font License), recortada a caracteres latinos con fontTools: unos 32 KB por grosor, en `datos/fonts` con su licencia.
- `base.html` declara `og:image` y `twitter:card` de imagen grande; cada página puede cambiar la imagen con el bloque `og_image`.

## Consecuencias

- Pillow es una dependencia más. Tiene ruedas binarias para Linux, así que funciona en Vercel y en Docker sin compilar nada.
- Cada imagen tarda unos milisegundos y unas pocas consultas; la caché evita repetirlo.
