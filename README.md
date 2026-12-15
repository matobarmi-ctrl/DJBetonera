# DJ Betonera 🎧

Aplicación de escritorio para Windows, gratuita y sin anuncios. Sirve para **descargar canciones en la mejor calidad disponible** y **separarlas en pistas** (voz, batería, bajo, guitarra, piano…) para mezclarlas.

Es un regalo de cumpleaños para William. Por eso está pensada para usarse con letra grande, alto contraste, mouse y atajos de teclado.

![Ícono](recursos/icono.png)

## Qué hace (versión 0.1)

| Pestaña | Función |
|---|---|
| **① Descargar** | Pega un enlace de YouTube u otro sitio y baja el audio. En «Calidad original» **no se vuelve a comprimir**. Cada canción se guarda en la carpeta de su género (Tropical, Pop, Tecno, Disco, Salsa, Rancheras…). |
| **② Separar pistas** | Separa una canción en 2, 4 o 6 pistas con modelos de IA que funcionan **sin internet**. Cada pista se puede escuchar dentro de la app y se guarda en FLAC, WAV o MP3 para abrirla en Audition. |

Accesibilidad:
- Letra escalable con `Ctrl +` y `Ctrl −`.
- Tema oscuro y tema claro, ambos con contraste WCAG AA o superior (se verifica en `tests/test_contraste.py`).
- Foco de teclado visible y textos accesibles para lector de pantalla.
- Atajos: `Ctrl+1` y `Ctrl+2` para cambiar de pestaña, `Enter` para descargar, `Esc` para cancelar y `F1` para la ayuda.

## Instalar (para William)

1. Ir a **Actions → Compilar para Windows** (o a **Releases**) y descargar `DJBetonera-Instalador-….exe`.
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
- [ ] **v0.2, Mezclador «base ajustable»**:
  - Detecta el BPM y el compás de cada canción.
  - Lleva todas las canciones a un mismo tempo, sin cambiar el tono, para que dejen de desincronizarse.
  - Exporta pistas ya alineadas para Audition.
- [ ] **v0.3, Efectos**:
  - Eco y delay a tempo, reverb y filtros.
  - Preset «Final apoteósico»: subida de filtro, redoble, eco que se repite al ritmo y reverb larga.
- [ ] Exportar archivos `.stem.mp4`, compatibles con Mixxx 2.6, para mezclar en vivo.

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
