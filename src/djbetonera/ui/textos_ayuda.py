"""Textos del modo tutorial, en un solo lugar para revisarlos y corregirlos fácil."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .tutorial import ayuda

if TYPE_CHECKING:
    from .ventana import VentanaPrincipal


def aplicar(v: "VentanaPrincipal") -> None:
    # ----------------------------------------------------------- cabecera
    ayuda(v.btn_menos, "Achicar la letra", "Hace más chica toda la letra de la aplicación. Atajo: Ctrl y la tecla menos.")
    ayuda(v.btn_mas, "Agrandar la letra", "Hace más grande toda la letra de la aplicación. Atajo: Ctrl y la tecla más.")
    ayuda(v.btn_tema, "Fondo claro u oscuro", "Cambia los colores de la pantalla. Usa el que te canse menos la vista.")
    ayuda(v.btn_ideas, "Ideas y recomendaciones",
          "Abre una ventana para escribir qué le mejorarías a la aplicación, qué falló o qué te gustó. "
          "Todo se guarda y se revisa para las próximas versiones.")
    ayuda(v.btn_informe, "Informe de errores",
          "Si algo falló o la app se cerró sola, presiona aquí: se abre un correo para Matías con todo lo que "
          "necesita para arreglarlo. Solo tienes que presionar Enviar.")
    ayuda(v.btn_actualizar, "Buscar actualización",
          "Revisa si hay una versión nueva de DJ Betonera. Si la hay, la descarga, comprueba que esté sana y la "
          "instala sola. Tus canciones y mezclas no se tocan.")
    ayuda(v.btn_ayuda, "Ayuda", "Abre las instrucciones paso a paso y la lista de atajos de teclado. Atajo: F1.")
    ayuda(v.btn_tutorial, "Modo tutorial",
          "Cuando está encendido, al dejar el mouse quieto sobre algo aparece una explicación como esta. "
          "Haz clic para apagarlo o encenderlo.")
    v.pestanas.setTabToolTip(0, "<b>1. Descargar</b><br>Baja canciones desde un enlace de YouTube u otro sitio, "
                                "en la mejor calidad disponible y sin anuncios.")
    v.pestanas.setTabToolTip(1, "<b>2. Separar pistas</b><br>Divide una canción en voz, batería, bajo y otros "
                                "instrumentos, para usarlos por separado.")
    v.pestanas.setTabToolTip(2, "<b>3. Editor de mezcla</b><br>Arma tu megamix con pistas y efectos, todo al mismo "
                                "ritmo, como en Audition.")

    # ----------------------------------------------------------- descargar
    d = v.pestana_descargar
    ayuda(d.campo_enlace, "Nombre o enlace",
          "Escribe el nombre de la canción o del artista y presiona Enter para buscarla en YouTube. "
          "También puedes pegar un enlace directo y se descargará.")
    ayuda(d.btn_buscar, "Buscar en YouTube",
          "Busca canciones con las palabras que escribiste y muestra una lista para elegir cuál descargar.")
    ayuda(d.resultados, "Resultados de la búsqueda",
          "Canciones encontradas, con su canal y duración. Doble clic en una para descargarla.")
    ayuda(d.btn_bajar_resultado, "Descargar la elegida",
          "Descarga el resultado marcado con el formato y el género elegidos abajo.")
    ayuda(d.btn_cerrar_resultados, "Cerrar resultados", "Oculta la lista de resultados.")
    ayuda(d.btn_pegar, "Pegar enlace",
          "Pone en el cuadro lo último que copiaste. En el navegador, copia la dirección de la canción y luego presiona aquí.")
    ayuda(d.combo_formato, "Formato del archivo",
          "«Calidad original» guarda el audio tal como viene, sin perder nada. FLAC tampoco pierde calidad. "
          "MP3 sirve en cualquier aparato, pero pierde un poco.")
    ayuda(d.combo_genero, "Género",
          "La canción se guarda en una carpeta con este nombre, para tenerlas ordenadas. Puedes escribir un género nuevo.")
    ayuda(d.btn_carpeta, "Cambiar carpeta", "Elige en qué carpeta del computador se guardan las canciones descargadas.")
    ayuda(d.btn_descargar, "Descargar",
          "Si pegaste un enlace, baja esa canción. Si escribiste un nombre, primero la busca para que elijas.")
    ayuda(d.btn_cancelar, "Cancelar", "Detiene la descarga en curso. Atajo: Esc.")
    ayuda(d.lista, "Canciones descargadas",
          "Aquí aparecen tus canciones, con su género entre corchetes. Elige una para escucharla, separarla o "
          "mezclarla. También puedes arrastrarla hasta la pestaña «③ Editor de mezcla»: se abre sola y la sueltas "
          "en la pista que quieras.")
    ayuda(d.btn_escuchar, "Escuchar", "Reproduce la canción elegida. Presiona de nuevo para detenerla.")
    ayuda(d.btn_separar, "Separar pistas", "Lleva la canción elegida a la pestaña 2 para separar su voz e instrumentos.")
    ayuda(d.btn_mezclar, "Agregar a la mezcla", "Pone la canción elegida al final de tu mezcla, en el Editor (pestaña 3).")
    ayuda(d.btn_abrir, "Abrir carpeta", "Muestra la canción elegida en el Explorador de Windows.")

    # ----------------------------------------------------------- separar
    s = v.pestana_separar
    ayuda(s.zona, "Canción a separar", "Arrastra aquí una canción desde una carpeta, o usa el botón «Elegir canción».")
    ayuda(s.btn_elegir, "Elegir canción", "Busca en el computador la canción que quieres separar.")
    for radio in s.grupo_modos.buttons():
        from .. import separador

        modo = separador.MODOS[radio.property("clave")]
        pistas = ", ".join(separador.NOMBRES_PISTAS[p] for p in modo.pistas)
        ayuda(radio, modo.nombre, f"{modo.descripcion} Resultado: {pistas}.")
    ayuda(s.combo_fmt, "Formato de las pistas",
          "FLAC no pierde calidad y pesa menos que WAV. Los dos se abren en Audition. MP3 pesa poco, pero pierde algo de calidad.")
    ayuda(s.btn_separar, "Separar pistas",
          "Empieza a separar. En este computador puede tardar varios minutos por canción; mientras, puedes usar otras pestañas.")
    ayuda(s.btn_cancelar, "Cancelar", "Detiene la separación en curso. Atajo: Esc.")
    ayuda(s.lista, "Pistas obtenidas", "Las pistas que salieron de la canción. Doble clic en una para escucharla.")
    ayuda(s.btn_escuchar, "Escuchar pista", "Reproduce la pista elegida para revisar cómo quedó.")
    ayuda(s.btn_abrir, "Abrir carpeta", "Muestra en el Explorador la carpeta donde quedaron las pistas.")

    # ----------------------------------------------------------- editor
    e = v.pestana_mezclar
    ayuda(e.btn_inicio, "Ir al comienzo", "Lleva el cabezal rojo al principio de la mezcla. Atajo: tecla Inicio.")
    ayuda(e.btn_play, "Escuchar / Pausa", "Reproduce la mezcla desde el cabezal rojo. Atajo: barra espaciadora.")
    ayuda(e.btn_stop, "Detener", "Para la reproducción y vuelve a donde empezaste a escuchar.")
    ayuda(e.lbl_tiempo, "Posición",
          "Dónde está el cabezal: minutos y segundos, y luego compás y pulso (11.3 = compás 11, tercer pulso).")
    ayuda(e.spin_bpm, "Tempo base",
          "La velocidad de toda la mezcla, en pulsos por minuto (BPM). Todas las canciones se ajustan solas a este "
          "tempo sin cambiar el tono, por eso no se desincronizan.")
    ayuda(e.combo_iman, "Imán",
          "Al mover o recortar un clip, este se pega al compás o al pulso más cercano, para que quede justo a tiempo. "
          "«Sin imán» lo deja libre.")
    ayuda(e.btn_zoom_menos, "Alejar", "Muestra más tiempo en la pantalla. También: Ctrl y la rueda del mouse.")
    ayuda(e.btn_zoom_mas, "Acercar", "Muestra más detalle para ajustes finos. También: Ctrl y la rueda del mouse.")
    ayuda(e.btn_ver_todo, "Ver todo", "Ajusta el zoom para ver la mezcla completa de una vez.")
    ayuda(e.btn_armar, "Armar automáticamente",
          "Primero elige varias canciones en la Biblioteca (con Ctrl). La app las encadena al mismo ritmo, con "
          "fundidos entre una y otra. Después puedes retocarlas a tu gusto.")
    ayuda(e.btn_pista, "Agregar pista", "Suma una pista vacía abajo, para poner más canciones o efectos encima.")
    ayuda(e.btn_deshacer, "Deshacer", "Vuelve atrás el último cambio. Puedes deshacer muchas veces. Atajo: Ctrl+Z.")
    ayuda(e.btn_rehacer, "Rehacer", "Vuelve a aplicar lo que deshiciste. Atajo: Ctrl+Y.")
    ayuda(e.btn_archivo, "Menú de la mezcla",
          "Empezar una mezcla nueva, abrir una guardada, guardarla con un nombre (Ctrl+S), ver la información "
          "de los temas (y guardarla en texto) o exportar cada pista por separado para Audition. La mezcla también se guarda sola mientras trabajas.")
    ayuda(e.btn_exportar, "Exportar mezcla",
          "Crea el archivo final de audio (MP3, FLAC o WAV) con todo mezclado, listo para escuchar donde quieras. Atajo: Ctrl+E.")
    ayuda(e.btn_cancelar, "Cancelar", "Detiene la exportación o el armado automático en curso. Atajo: Esc.")
    ayuda(e.vista, "Línea de tiempo",
          "Cada franja es una pista y cada bloque de color es un clip. Haz clic en un espacio vacío para mover el "
          "cabezal rojo. Ctrl y la rueda hacen zoom; Mayúscula y la rueda avanzan hacia los lados.")
    ayuda(e.regla, "Regla de compases", "Los números son los compases. Haz clic o arrastra aquí para mover el cabezal rojo.")
    e.lateral.setTabToolTip(0, "<b>Biblioteca</b><br>Tus canciones, pistas separadas y efectos de sonido.")
    e.lateral.setTabToolTip(1, "<b>Clip</b><br>Ajustes precisos del clip elegido. También se abre con doble clic en un clip.")
    b = e.biblioteca
    ayuda(b.buscador, "Buscar", "Escribe parte de un nombre (por ejemplo «bocina» o «salsa») para encontrarlo rápido.")
    ayuda(b.arbol, "Biblioteca",
          "Arrastra cualquier elemento a una pista de la derecha: la pista se ilumina donde caerá. Clic derecho: "
          "«Agregar a la pista». Doble clic para escucharlo. Con Ctrl eliges varios.")
    ayuda(b.btn_escuchar, "Escuchar", "Reproduce el elemento elegido, para probarlo antes de usarlo.")
    ayuda(b.btn_agregar, "Poner en la pista",
          "Coloca lo elegido en el cabezal rojo, en la pista del clip seleccionado (o en la primera). Atajo: Enter.")
    ayuda(b.btn_actualizar, "Actualizar", "Vuelve a leer las carpetas, por si descargaste o separaste algo nuevo.")
    ayuda(e.p_compas, "Empieza en el compás", "En qué compás empieza el clip. 5.50 significa a la mitad del compás 5.")
    ayuda(e.p_duracion, "Duración", "Cuántos compases dura el clip. Al achicarlo se corta el final.")
    ayuda(e.p_fi, "Fundido de entrada", "En cuántos pulsos sube el volumen desde el silencio. 0 = entra de golpe.")
    ayuda(e.p_fo, "Fundido de salida", "En cuántos pulsos baja el volumen hasta el silencio. 0 = se corta de golpe.")
    ayuda(e.p_vol, "Volumen del clip", "Sube o baja solo este clip. Las canciones ya vienen igualadas de volumen.")
    ayuda(e.p_efecto, "Efecto", "Eco a tempo, reverberación de sala grande o sonido de radio antigua, solo para este clip.")
    ayuda(e.p_version, "Versión",
          "Usa la canción completa, sin voz, solo la voz o solo el ritmo. Requiere haberla separado en la pestaña 2.")
    ayuda(e.p_tono, "Tono",
          "Sube o baja el tono del clip en semitonos sin cambiar su velocidad. Útil para que dos canciones "
          "combinen mejor, o para voces más graves o agudas.")
    ayuda(e.p_bpm, "Tempo original",
          "El tempo que la app detectó en la canción. Si la canción queda «a destiempo», corrígelo aquí o "
          "márcalo con la tecla T. Se aplica a todos los clips de esa canción.")
    ayuda(e.p_tap, "Marcar el ritmo",
          "Presiona este botón (o la tecla T) al ritmo de la canción, al menos 4 veces, y la app calcula su tempo.")
    ayuda(e.p_atras, "Pulso medio tiempo antes",
          "Si los golpes de esta canción suenan corridos respecto de las demás, muévelos medio pulso hacia atrás.")
    ayuda(e.p_adelante, "Pulso medio tiempo después",
          "Si los golpes de esta canción suenan corridos respecto de las demás, muévelos medio pulso hacia adelante.")
    ayuda(e.btn_metronomo, "Metrónomo",
          "Al escuchar, suena un clic en cada pulso (más agudo al empezar cada compás). Sirve para comprobar de "
          "oído que todo va al ritmo. Atajo: tecla M en la línea de tiempo.")
    ayuda(e.p_dividir, "Dividir", "Corta el clip en dos justo donde está el cabezal rojo. Atajo: tecla S.")
    ayuda(e.p_duplicar, "Duplicar", "Hace una copia del clip y la pone justo después. Atajo: Ctrl+D.")
    ayuda(e.p_eliminar, "Eliminar", "Quita el clip de la mezcla (se puede deshacer). Atajo: tecla Supr.")


def aplicar_cabecera_pista(cab) -> None:
    ayuda(cab.nombre, "Nombre de la pista", "Haz clic para cambiarle el nombre, por ejemplo «Voces» o «Efectos».")
    ayuda(cab.btn_m, "Silenciar (Mute)", "Apaga esta pista mientras escuchas. Presiona de nuevo para volver a oírla.")
    ayuda(cab.btn_s, "Solo", "Escucha solamente esta pista (y las otras que también tengan Solo encendido).")
    ayuda(cab.btn_x, "Eliminar pista", "Borra la pista y todo lo que tiene. Se puede deshacer con Ctrl+Z.")
    ayuda(cab.vol, "Volumen de la pista", "Arrástralo para subir o bajar todo lo que suena en esta pista.")
    ayuda(cab.lbl_vol, "Volumen actual", "Muestra el volumen de la pista. Haz clic para volver a 0 dB (normal).")
