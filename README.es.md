<div align="center">

<img src="assets/logo.png" alt="SweetSpot" width="160">

# SweetSpot

**El punto dulce de cada juego en tu consola portátil con SteamOS: los mejores ajustes gráficos para los FPS y la batería que quieres.**

[![Licencia: GPL-3.0](https://img.shields.io/github/license/Cenadros/sweetspot-decky)](LICENSE)
[![Última versión](https://img.shields.io/github/v/release/Cenadros/sweetspot-decky?label=versi%C3%B3n)](https://github.com/Cenadros/sweetspot-decky/releases)
[![Descargas](https://img.shields.io/github/downloads/Cenadros/sweetspot-decky/total?label=descargas)](https://github.com/Cenadros/sweetspot-decky/releases)
[![Decky Loader](https://img.shields.io/badge/Decky%20Loader-plugin-1a9fff)](https://github.com/SteamDeckHomebrew/decky-loader)

[English](README.md) · **Español**

<img src="assets/cover.es.png" alt="SweetSpot en el menú rápido" width="800">

</div>

SweetSpot es un plugin de [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) que calcula, juego a juego,
los ajustes gráficos óptimos para tu consola y los aplica con un botón, junto con el límite de potencia y el de FPS.
Tú eliges una prioridad (Batería, Equilibrado o Calidad) y un objetivo de FPS; SweetSpot pone tus ajustes al lado de
los óptimos y aprende de tus partidas para mejorarlos. Incluye perfiles probados para algunos juegos; en los demás
lee el archivo de ajustes del propio juego y aprende sus opciones en tu consola.

**Nunca cambia nada por su cuenta.** Todo son sugerencias hasta que pulsas «Optimizar», y siempre puedes volver atrás.

> [!WARNING]
> SweetSpot pide a Decky ejecutarse como **root**, solo para poder fijar el límite de potencia en consolas ASUS cuando
> SteamOS no puede. Nada más arrancar, todo el plugin vuelve a tu usuario normal salvo un ayudante mínimo que
> únicamente sabe escribir los límites de potencia. Detalles en [Permisos](#permisos).

## Índice

- [Funciones](#funciones)
- [Capturas](#capturas)
- [Consolas compatibles](#consolas-compatibles)
- [Instalación](#instalación)
- [Desinstalación](#desinstalación)
- [Permisos](#permisos)
- [Privacidad](#privacidad)
- [Desarrollo](#desarrollo)
- [Créditos y licencia](#créditos-y-licencia)

## Funciones

- **Gráficos óptimos para cada juego**: una tabla con cada ajuste como lo tienes y su valor óptimo para tu consola.
  «Optimizar» los escribe en el archivo de configuración del propio juego, tras guardar una copia; «Restaurar mis
  ajustes» devuelve los tuyos. Los juegos sin perfil incluido se aprenden en la consola. Si el juego está abierto, los
  gráficos se escriben al cerrarlo.
- **Investigación con IA (experimental, desactivada de serie)**: en Ajustes avanzados, al final de «Tus juegos», puedes
  activar una investigación opcional que pregunta a tu propio [Claude Code](https://claude.com/claude-code) qué
  significan los ajustes gráficos de un juego. Solo se ejecuta cuando la pides en un juego, y su propuesta pasa por las mismas comprobaciones y el
  mismo «Optimizar» que cualquier otra. SweetSpot funciona igual sin ella, sin Claude y sin internet. Ver
  [Privacidad](#privacidad).
- **Prioridad y objetivo de FPS, por juego**: Batería (mínimos vatios), Equilibrado (buena imagen, gasto moderado) o
  Calidad (máxima imagen), con FPS automáticos (40 en Batería, 60 en las demás) o cualquier objetivo de 20 a la frecuencia de la pantalla.
- **Límites de potencia y de FPS** guardados en los ajustes de rendimiento por juego de Steam. En la Steam Deck la
  frecuencia de la pantalla solo se la pide SweetSpot a Steam junto con ese límite de FPS: un múltiplo de los FPS, cuando la pantalla lo tiene (25 FPS → 50 Hz),
  para que el movimiento pueda ser fluido. No está garantizado: la pantalla puede quedar en otra frecuencia.
- **Aprende de tus partidas**: tras dos partidas parecidas te propone un cambio pequeño, como bajar un ajuste o
  subir los vatios. También avisa cuando lo que frena un juego es el procesador y no los gráficos, y ofrece un objetivo
  de FPS más bajo que sí alcanza.
- **Avisos durante la partida**: FPS por debajo del objetivo durante unos minutos (el panel muestra entonces qué
  cambiar), temperatura alta o batería baja.
- **Medir**: FPS, consumo y temperatura de cada partida, frente a tu objetivo. (Lo que duraría la batería llena, estimado, está en Optimizar.) También puede
  comparar dos límites de potencia en la misma escena: SweetSpot baja el límite del juego solo durante una partida y
  comprueba después que vuelve el tuyo.
- **Compatibilidad**: versión de Proton y opciones de arranque recomendadas, y aviso si una versión de Proton hace que
  el juego se cierre.
- **Tus juegos de un vistazo**: el estado de cada juego en el panel y una etiqueta en la ficha de cada uno.
- **En español e inglés**, según el idioma de Steam.

## Capturas

<table>
  <tr>
    <td align="center"><img src="assets/screenshots/es/optimize.png" alt="Optimizar" width="200"><br><sub>Pestaña <b>Optimizar</b>: la prioridad; «llega a 56» es la media medida</sub></td>
    <td align="center"><img src="assets/screenshots/es/graphics.png" alt="Gráficos" width="200"><br><sub><b>Gráficos</b> (pestaña Optimizar): cada ajuste en su valor óptimo</sub></td>
    <td align="center"><img src="assets/screenshots/es/measure.png" alt="Medir" width="200"><br><sub>Pestaña <b>Medir</b>: tus partidas al objetivo actual y la autonomía</sub></td>
    <td align="center"><img src="assets/screenshots/es/compat.png" alt="Compatibilidad" width="200"><br><sub>Pestaña <b>Compatibilidad</b>: Proton y estabilidad</sub></td>
    <td align="center"><img src="assets/screenshots/es/list.png" alt="Tus juegos" width="200"><br><sub><b>Tus juegos</b>, sin ningún juego elegido</sub></td>
  </tr>
</table>

<p align="center"><img src="assets/screenshots/es/library.png" alt="Etiqueta en la ficha del juego" width="350"><br>
<sub>La etiqueta de SweetSpot en la ficha del juego</sub></p>

## Consolas compatibles

- **ASUS**
  - ROG Ally X: probado a diario.
  - ROG Ally: debería funcionar (misma interfaz de TDP `asus-armoury`), sin probar.
- **Valve**
  - Steam Deck LCD: probado en una unidad real, jugando (STAR WARS Episode I Racer: 60 FPS a unos 9 W; a 47 FPS la pantalla va a 47 Hz).
  - Steam Deck OLED: debería funcionar igual (pantalla de 90 Hz), sin probar.
- **Otras consolas con SteamOS** (Legion Go, MSI Claw…): sin probar. Los gráficos, la medición y el límite de FPS
  no dependen del modelo; el límite de potencia solo funciona donde SteamOS puede fijarlo.

Requisitos: SteamOS (modo juego) y [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader).

## Instalación

SweetSpot no está en la tienda de Decky: se instala desde sus [versiones en GitHub](https://github.com/Cenadros/sweetspot-decky/releases/latest),
directamente desde la consola. Necesita [Decky Loader](https://decky.xyz): si no lo tienes, instálalo antes (en el
modo escritorio, abre decky.xyz en el navegador, descarga el instalador, ejecútalo y vuelve al modo juego).

1. Pulsa el botón `···` (menú rápido), abre la pestaña de Decky (el icono del enchufe), pulsa el engranaje de arriba
   a la derecha, después *General*, y activa el **Modo desarrollador**. Puedes dejarlo activado; desactivarlo solo
   oculta la pestaña del paso siguiente.
2. En los ajustes de Decky, abre la nueva pestaña *Desarrollador*. Bajo *Instalar plugin desde URL*, selecciona el
   campo **URL** (se abre el teclado en pantalla) y escribe esta dirección tal cual, con mayúsculas incluidas:

   ```
   https://github.com/Cenadros/sweetspot-decky/releases/latest/download/sweetspot.zip
   ```

   Es más fácil en el modo escritorio: abre esta página en el navegador, copia la dirección y pégala en Decky con
   Steam abierto.
3. Pulsa *Instalar* (en la fila *Instalar plugin desde URL*). Decky avisa antes de que SweetSpot es un plugin de
   terceros (no revisado por el equipo de Decky); el aviso sale en inglés: el botón *Continue* se activa a los pocos segundos la primera vez; elígelo.
   Después Decky pregunta si quieres instalar SweetSpot: elige *Instalar*. En unos segundos aparece en la
   lista de plugins de Decky. Si Decky muestra un error, la dirección está mal escrita o la consola no tiene internet.
4. Vuelve a abrir el menú rápido: SweetSpot está en la pestaña de Decky.

Si la consola no tiene conexión, descarga `sweetspot.zip` en otro dispositivo, cópialo a la consola (memoria USB,
tarjeta microSD…) y pulsa *Navegar* junto a *Instalar plugin desde archivo ZIP* en la misma pestaña: tras el mismo
aviso, se abre un explorador para elegirlo.

**Para actualizar**: SweetSpot te avisa él mismo. Cuando sale una versión nueva, una tarjeta bajo las pestañas (y en
«Tus juegos») la muestra con sus novedades en tu idioma; «Actualizar» la descarga, la comprueba y se la pasa a Decky,
que te pide confirmación. Nunca se actualiza solo, ni con un juego abierto. Se conservan tus ajustes, tu historial de
partidas y las copias de seguridad de la configuración de tus juegos; SweetSpot hace una copia antes de adaptarlos a
la versión nueva. También puedes volver a instalar desde la misma dirección, como arriba.

## Desinstalación

Decky → *Ajustes → Plugins* → menú de SweetSpot → *Desinstalar*. Si aplicaste ajustes gráficos, usa antes
«Restaurar mis ajustes» en cada juego para volver a los tuyos (también quita el límite de FPS). Los límites de
potencia y FPS se quedan en los ajustes de rendimiento por juego de Steam, donde puedes cambiarlos.

Tus datos (partidas, mediciones y las copias de tus ajustes, en `~/homebrew/data/sweetspot/backups`) quedan en `~/homebrew/settings/sweetspot` y `~/homebrew/data/sweetspot`;
bórralos si no vas a volver a instalarlo.

## Permisos

Al arrancar como root, SweetSpot:

1. solo en consolas ASUS donde SteamOS no puede fijar el límite de potencia, lanza [`tdp_helper.py`](py_modules/advisor/tdp_helper.py), un ayudante de unas 60 líneas que solo lee y escribe los tres
   límites de potencia (`/sys/class/firmware-attributes/asus-armoury/attributes/ppt_*`), con un número entero de vatios
   y dentro del mínimo y máximo que da el propio sistema;
2. devuelve a tu usuario la propiedad de sus carpetas y **deja de ser root** para todo lo demás: archivos de los juegos,
   configuración de Steam, gamescope.

## Privacidad

SweetSpot no envía datos tuyos a ningún sitio. Solo consulta:

- **ProtonDB** (`protondb.com`), para la valoración de compatibilidad de cada juego;
- las **versiones de GitHub**, al arrancar SweetSpot o cuando lo compruebas, para avisarte de versiones nuevas de SweetSpot. Solo
  lee la lista de versiones; puedes apagarlo con «Avisar de versiones nuevas» en «Tus juegos».

Dónde guarda cada juego sus ajustes sale de un índice del [manifiesto de Ludusavi](https://github.com/mtkennerly/ludusavi-manifest)
(licencia MIT) que se incluye en el paquete al crearlo: SweetSpot no lo descarga. Sin él SweetSpot sigue funcionando
y encuentra el archivo de ajustes de menos juegos.

La **investigación con IA** es experimental y está desactivada. La activas en Ajustes avanzados, al final de «Tus
juegos», tras un aviso de lo que envía. Activarla no envía nada. Solo se ejecuta cuando la
pides en un juego, de uno en uno, después de recorrer la lista completa de lo que se enviará, valor por valor; si los ajustes del juego cambian entre
tanto, no se envía nada. Tu propio Claude Code (instalado y con la sesión iniciada en la consola, en un modo seguro
limitado a buscar en la web, en una carpeta vacía) recibe el nombre y el motor del juego, el modelo de consola y solo
los ajustes gráficos que SweetSpot reconoce, por su nombre corto y con valores simples: números, sí/no, números del registro, o una palabra solo si es una opción
gráfica conocida (como «High») o una que lista un perfil comprobado del juego. Se
dejan fuera los que parecen nombres, cuentas, correos, direcciones IP, rutas o identificadores, y el texto libre;
SweetSpot no envía tu cuenta de Steam, tus partidas guardadas, el historial ni las mediciones. Claude Code puede añadir
datos propios. Lo recibe Anthropic con tu cuenta de Claude y sus condiciones, y gasta cuota de tu plan (o se cobra a
tu clave de API). Desactivarla detiene una investigación en curso y descarta su respuesta; puedes borrar las
propuestas que guardó, y vuelve el perfil tuyo que una hubiera sustituido. El archivo oculto `ia_local` de versiones
de desarrollo ya no la activa.

## Desarrollo

Necesitas Node.js y [pnpm](https://pnpm.io) v9.

```bash
pnpm i
pnpm run build             # compila el frontend en dist/
bash scripts/package.sh    # crea out/sweetspot.zip
```

`scripts/actualizar.sh` compila e instala en la consola en un paso (necesita Steam con la depuración CEF activa en el
puerto 8080); con `--host NOMBRE` instala en otra consola por SSH (con clave). Los perfiles de cada juego están en [`profiles/`](profiles); los textos de la interfaz, en
[`src/i18n/`](src/i18n), y los del backend, en [`py_modules/advisor/i18n.py`](py_modules/advisor/i18n.py). Las notas de
diseño y el registro de pruebas (en inglés) están en [`docs/`](docs).
Tests: `python3 tests/test_<nombre>.py` (scripts sin pytest). Publicar versiones: [`docs/RELEASING.md`](docs/RELEASING.md) y
[`CHANGELOG.md`](CHANGELOG.md) (en inglés).

## Créditos y licencia

- [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) y su
  [plantilla de plugins](https://github.com/SteamDeckHomebrew/decky-plugin-template) (BSD-3-Clause).
- [Ludusavi Manifest](https://github.com/mtkennerly/ludusavi-manifest) y [ProtonDB](https://www.protondb.com).

SweetSpot se distribuye bajo la licencia [GPL-3.0](LICENSE).
