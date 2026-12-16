# DJ Betonera 🎧

Aplicación de escritorio para Windows, gratuita y sin anuncios. Sirve para **descargar canciones en la mejor calidad disponible** y **separarlas en pistas** (voz, batería, bajo, guitarra, piano…) para mezclarlas.

Es un regalo de cumpleaños para William. Por eso está pensada para usarse con letra grande, alto contraste, mouse y atajos de teclado.

![Ícono](recursos/icono.png)

## Qué hace (versión 0.3)

| Pestaña | Función |
|---|---|
| **① Descargar** | Pega un enlace de YouTube u otro sitio y baja el audio. En «Calidad original» **no se vuelve a comprimir**. Cada canción se guarda en la carpeta de su género (Tropical, Pop, Tecno, Disco, Salsa, Rancheras…). |
| **② Separar pistas** | Separa una canción en 2, 4 o 6 pistas con modelos de IA que funcionan **sin internet**. Cada pista se puede escuchar dentro de la app y se guarda en FLAC, WAV o MP3 para abrirla en Audition. |
| **③ Editor de mezcla** | Editor **multipista al estilo Adobe Audition**: biblioteca con canciones, pistas separadas y **141 efectos de sonido**; pistas con onda, regla en compases y cabezal; clips que se mueven, recortan y llevan fundidos con el mouse. Todo queda **ajustado al tempo base** y pegado al compás, así que nada se desincroniza. Incluye Mute/Solo/volumen por pista, efectos por clip (eco, reverb, radio), versiones sin voz o solo voz, **Armar automáticamente** para encadenar 10 canciones en segundos, deshacer, autoguardado y exportación a MP3/FLAC/WAV. |

Accesibilidad:
- Letra escalable con `Ctrl +` y `Ctrl −`.
- Tema oscuro y tema claro, ambos con contraste WCAG AA o superior (se verifica en `tests/test_contraste.py`).
- Foco de teclado visible y textos accesibles para lector de pantalla.
- Atajos: `Ctrl+1/2/3` para las pestañas, `Espacio` para escuchar, `S` para dividir, `Ctrl+D` para duplicar, `Supr` para eliminar, `Ctrl+Z/Y` para deshacer y rehacer, flechas para mover clips, `Ctrl+rueda` para el zoom, `Esc` para cancelar y `F1` para la ayuda.
- Diseñado y probado para pantallas de 1366×768.
- **Modo tutorial 💡**: si se deja el mouse quieto sobre cualquier botón, campo o zona, aparece una explicación breve con letra grande. Se apaga y enciende con un botón, y la preferencia queda guardada. Una prueba automática exige que todo control tenga su explicación.

## Instalar (para William)

1. Ir a **Releases** y descargar `DJBetonera-Instalador-….exe` (la primera vez; después basta el botón **⟳ Actualizar**).
2. Abrirlo y seguir los pasos. No necesita permisos de administrador y crea un acceso directo en el escritorio.
3. La música queda en `E:\DJ Betonera\` (se elige automáticamente el disco con más espacio libre).

## Base de conocimiento del proyecto

### Equipo de William
- Intel Core i3-7020U (2 núcleos), 8 GB de RAM, Intel HD Graphics 620 y Windows 11 24H2.
- Disco C: SSD con 136 GB libres. Disco E: con 811 GB libres.
- Trabaja en **Adobe Audition** y arma sus mezclas pieza por pieza. También quiere mezclar en vivo.
- Escucha y mezcla tropical, pop, tecno, disco, salsa y rancheras.
- Lo que más le cuesta: que las canciones **se desincronizan** al mezclarlas y la **demora** de los descargadores actuales.
- Lo que quiere: una **base de ritmo ajustable** para todo tipo de música, quitar voces, eco y «finales apoteósicos».

### Decisiones técnicas

| Pieza | Elección | Motivo |
|---|---|---|
| Descarga | [yt-dlp](https://github.com/yt-dlp/yt-dlp) + Deno | Es el estándar abierto. Desde nov-2025 YouTube exige un runtime JS (Deno), que viene incluido. No ejecuta código remoto (`remote_components=[]`). |
| Tempo y efectos | [pedalboard](https://github.com/spotify/pedalboard) (Spotify) con Rubber Band | Usa el motor R2 con transientes nítidos. El motor R3 «alta calidad» corre el bombo hasta ±40 ms y desincroniza, como se midió en `tests/test_mezclador.py`. Los efectos (reverb, delay, filtros, compresor, limitador) son de calidad profesional. |
| Análisis de ritmo | librosa + ajuste propio de grilla | Tempo con error menor a 0,02 % y compás con ±25 ms en pruebas. Se puede corregir a mano tocando el ritmo con la tecla T, útil para rancheras de tempo libre. |
| Editor | Qt (QGraphicsView) + sounddevice | Cada canción se ajusta una vez al tempo y queda en caché en disco (mmap), así 10 canciones no llenan los 8 GB de RAM. En vivo solo se suman buffers: 0,07 ms por bloque. |
| Efectos de sonido | [sfx-kit](https://github.com/wyzowl/sfx-kit) + [Sonic Pi](https://github.com/sonic-pi-net/sonic-pi/tree/main/etc/samples) + sintetizados | Todo CC0 (dominio público), con el detalle en `efectos/LICENCIAS.md`. Se generan con `scripts/preparar_efectos.py`. |
| Separación | [audio-separator](https://github.com/nomadkaraoke/python-audio-separator) | Reúne los modelos de UVR y Demucs v4 en una librería mantenida. El repositorio original de Demucs fue archivado en 2025. |
| Interfaz | PySide6 (Qt) | Nativa, accesible y con reproductor de audio integrado. |
| Empaquetado | PyInstaller + Inno Setup en GitHub Actions | Se compila solo en Windows y se verifica con `--diagnostico` antes de publicar. |

### Modos de separación y rendimiento esperado en un PC de 2 núcleos

| Modo | Modelo | Tiempo aproximado por canción de 4 min |
|---|---|---|
| Voz y música · rápido | UVR-MDX-NET Inst HQ 3 | 8–12 min |
| Banda en 4 pistas | Demucs v4 `htdemucs` | 6–10 min |
| Banda en 6 instrumentos | Demucs v4 `htdemucs_6s` | 6–10 min |
| Voz y música · máxima calidad | BS-Roformer (se descarga la primera vez, unos 600 MB) | 40+ min |

Los tiempos se midieron en un entorno de 2 núcleos sin GPU. En el PC de William pueden variar.

## Hoja de ruta

- [x] **v0.1**: descargar y separar.
- [x] **v0.2**: motor de mezcla con tempo base, transiciones en compás, efectos y final apoteósico.
- [x] **v0.3**: editor multipista con biblioteca de efectos.
- [ ] Automatización de volumen y filtro dentro de un clip (curvas).
- [ ] Más efectos en vivo por pista (ecualizador de 3 bandas).
- [ ] Detección de tonalidad para sugerir canciones que combinan.
- [ ] Mezcla en vivo con dos platos, o exportar `.stem.mp4` para Mixxx 2.6.

## Publicar una versión nueva

1. Cambia `__version__` en `src/djbetonera/__init__.py` (por ejemplo, a `0.4.1`).
2. Agrega arriba en `NOVEDADES.md` una sección `## 0.4.1` con los cambios, en lenguaje simple: es lo que verá William.
3. Sube los cambios a `main`. GitHub Actions compila, prueba, revisa el `.exe` con `--diagnostico` y publica la Release con el instalador y su huella `.sha256`.
4. En el PC de William, el botón **⟳ Actualizar** la encuentra, la descarga, verifica la huella y la instala sola.

## Desarrollo

```bash
python -m venv .venv && .venv\Scripts\activate      # Windows
pip install -r requirements-dev.txt
python -m pytest                                    # pruebas
set PYTHONPATH=src && python -m djbetonera          # abrir la app
python -m djbetonera --diagnostico                  # revisar que todo funcione
```

## Aviso

Descargar contenido de YouTube puede ir contra sus términos de servicio, y las canciones tienen derechos de autor. Esta herramienta es para uso personal y doméstico.

Licencia MIT. Usa software de terceros con sus propias licencias: FFmpeg (GPL), Deno (MIT), yt-dlp (Unlicense), audio-separator (MIT), Demucs (MIT) y Qt/PySide6 (LGPL).
