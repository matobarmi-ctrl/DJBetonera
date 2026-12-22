# Novedades de DJ Betonera

## Próxima versión (sin publicar)
- **Música de tu PC en la biblioteca** (editor, botón 📂 bajo la lista): agrega una carpeta completa (con sus
  subcarpetas) o elige varias canciones a la vez (Ctrl o Mayús). Aparecen en «💻 Música de mi PC», justo bajo
  «Mis canciones», y se arrastran o se ponen en una pista igual que las descargadas. Nada se copia ni se mueve;
  la app recuerda las carpetas para la próxima vez. Clic derecho en una carpeta para quitarla (no borra nada).
- **Información del tema elegido**: al elegir una canción de la biblioteca, debajo de la lista se ve su título,
  artista, formato y duración, sin trabar la ventana. (Idea 4945effc)

## 0.8.0
- **Información de los temas** (menú «📁 Mezcla»): una ventana muestra cada canción de la mezcla en el orden en que
  suena, con título, artista, formato, BPM, duración y los cambios que le hiciste.
- **Lista en archivo de texto**: esa información se guarda en un .txt que se lee en el Bloc de notas. Con el mismo
  archivo («Abrir mezcla o lista…») vuelven las canciones al editor, en el mismo orden y con los mismos cambios.
  Si una canción cambió de carpeta, la app la busca por su nombre. (Idea 879cd73b)

## 0.7.0
- **Más espacio para mezclar** (un punto medio entre la app de antes y Audition): el editor tiene una sola barra
  de herramientas arriba, la línea de tiempo al centro y abajo el transporte (Escuchar, Detener, reloj) junto con
  los avisos, como en Audition. Botones, pestañas y campos son más bajos y con menos relleno. En pantallas de
  notebook la ventana se abre maximizada. En 1366×768 ahora se ven 4 pistas en vez de 3.
- **Cancelar en el editor**: al exportar la mezcla, exportar las pistas para Audition o armar
  automáticamente, aparece un botón **Cancelar** junto a la barra de avance (también funciona la tecla **Esc**).
  Se detiene en segundos y no deja archivos a medias. Al cerrar la app durante una exportación, esta se
  detiene de verdad. (Idea 128919ee)
- **Achicar o agrandar la letra ya no traba la app**: varios clics seguidos (o mantener Ctrl y −) se juntan en
  un solo cambio. Antes cada clic congelaba la ventana un momento y, con una mezcla en curso, la app podía cerrarse.
- **🐞 Informe**: nuevo botón arriba. Con un clic abre un correo para Matías con la versión, el equipo y los
  últimos errores; el informe completo también queda copiado y guardado en el PC.
- Si la app se cierra de golpe, ahora queda anotado dónde estaba (`cierres.log`) y, al abrirla de nuevo,
  ofrece enviar el informe. Los avisos de error también traen el botón «🐞 Enviar informe».
- Las ideas e informes ahora llegan a **ma.tobar.mi@gmail.com** (se cambia solo en los PC que tenían el correo anterior).
- **Diseño nuevo «neón»**: azul noche con violeta y celeste, botones redondeados, pestañas tipo píldora,
  barras de avance y volumen con degradado, interruptores en vez de casillas e íconos de línea (▶ ⏸ ■, descargar,
  buscar, carpeta, ecualizador, estrella…). El tema claro también pasa a violeta. Todos los textos siguen con alto
  contraste.
- **Más liviana**: dibujar la línea de tiempo ya no revisa el disco en cada repintado (≈ 30 veces menos trabajo por
  clip) y el reloj del editor no rehace su letra 30 veces por segundo mientras suena la mezcla.

## 0.6.1
- **💬 Ideas** ya viene lista para enviar: cada idea abre Gmail con el mensaje dirigido a Matías.

## 0.6.0
- **Canciones largas y FLAC sin trabarse**: ahora se preparan de a trozos de 20 segundos, directo al disco.
  La memoria usada es la misma para una canción de 3 minutos que para una de 1 hora
  (antes, una de 20 minutos llegaba a usar más de 2 GB y el PC se pegaba).
- Detectar el ritmo de una canción larga es 3 veces más rápido (solo se analizan los primeros 4 minutos).
- **Exportar** mezclas largas también va de a trozos: usa muy poca memoria y suena igual.
- Barra de avance con porcentaje por canción («Preparando «X»: 45 %») y **mensajes amables**
  mientras se trabaja («Estamos trabajando, mezclando para ti… 🎧»), también al buscar, descargar y separar.
- **💬 Ideas**: nueva ventana para escribir qué mejorar, qué falló o qué te gustó. Se guarda en el PC
  y, si pones un correo, se envía con un clic para revisarlo en las próximas versiones.

## 0.5.1
- **🔊 Sonido**: volumen general arriba y elección de la salida (parlantes, audífonos, equipo de audio), con botón para probar.
- **Arrastrar más fácil**: arrastra una canción desde la lista de Descargar hasta la pestaña «③ Editor de mezcla» (se abre sola) y suéltala en la pista que quieras.
- Al arrastrar, la pista de destino se ilumina y una línea muestra dónde caerá la canción.
- Clic derecho en la Biblioteca: «Agregar a la pista» sin necesidad de arrastrar. Los géneros se ven abiertos.

## 0.5.0
- **Buscar por nombre**: escribe la canción o el artista y elige entre los resultados de YouTube, sin copiar enlaces.
- **Editor**: corregir el tempo de una canción (o marcarlo con la tecla T) y moverle el pulso si queda a destiempo.
- **Tono** por clip, para subir o bajar una canción en semitonos sin cambiar su velocidad.
- **🥁 Metrónomo** al escuchar, para comprobar de oído que todo va al ritmo.
- **Pistas para Audition**: exporta cada pista como WAV, ya sincronizadas (menú «📁 Mezcla»).
- Más estable: se corrigieron 11 problemas encontrados en una revisión a fondo (por ejemplo, canciones que
  podían quedar sin sonido después de cambiar el tempo, o un cierre inesperado al buscar).
- Si algo falla, se guarda un informe y la app sigue funcionando. La mezcla se guarda de forma segura
  y con copia de respaldo.
- Bienvenida de cumpleaños 🎉.

## 0.4.1
- Corrección: el botón **⟳ Actualizar** ahora reconoce bien las versiones publicadas.

## 0.4.0
- Botón **⟳ Actualizar**: busca versiones nuevas, las descarga, verifica que estén sanas y las instala solo.
- Una vez al día revisa sin molestar; si hay algo nuevo, el botón avisa con «¡Nueva versión!».

## 0.3.1
- **Modo tutorial 💡**: explicación de cada botón al dejar el mouse encima. Se apaga con un clic.

## 0.3.0
- **Editor de mezcla** estilo Audition: pistas, ondas, fundidos, efectos y todo al mismo ritmo.
- Biblioteca con 141 efectos de sonido: bocinas, scratch, subidas, impactos y más.

## 0.2.0
- Detección de tempo y compases; mezcla automática con final apoteósico.

## 0.1.0
- Descarga en la mejor calidad y separación de voz e instrumentos.
