<div align="center">

<img src="assets/logo.png" alt="SweetSpot" width="160">

# SweetSpot

**El punto dulce de cada juego en tu consola portátil con SteamOS: FPS, batería y temperatura, en equilibrio.**

[![Licencia: GPL-3.0](https://img.shields.io/github/license/Cenadros/sweetspot-decky)](LICENSE)
[![Última versión](https://img.shields.io/github/v/release/Cenadros/sweetspot-decky?include_prereleases&label=versi%C3%B3n)](https://github.com/Cenadros/sweetspot-decky/releases)
[![Descargas](https://img.shields.io/github/downloads/Cenadros/sweetspot-decky/total?label=descargas)](https://github.com/Cenadros/sweetspot-decky/releases)
[![Decky Loader](https://img.shields.io/badge/Decky%20Loader-plugin-1a9fff)](https://github.com/SteamDeckHomebrew/decky-loader)

[English](README.md) · **Español**

<img src="assets/cover.es.png" alt="SweetSpot en el menú rápido" width="800">

</div>

SweetSpot es un plugin de [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) que te dice, juego a juego,
qué configuración usar y la aplica con un clic: ajustes gráficos, versión de Proton, opciones de arranque, TDP y límite
de FPS. Mide cómo va cada juego mientras juegas y ajusta sus recomendaciones con tus propios datos.

**Nunca cambia nada por su cuenta.** Todo son sugerencias hasta que pulsas «Optimizar», y siempre puedes volver atrás.

> [!WARNING]
> SweetSpot pide a Decky ejecutarse como **root**, solo para poder cambiar el TDP. Nada más arrancar, todo el plugin
> vuelve a tu usuario normal salvo un ayudante mínimo que únicamente sabe escribir los límites de potencia. Detalles en [Permisos](#permisos).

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

- **Prioridad y FPS objetivo por juego**: Batería, Equilibrado o Imagen, con FPS automáticos o el número de FPS que elijas (de 20 a la frecuencia de la pantalla). A los mismos FPS se juega gastando menos o con mejor imagen.
- **¿Qué quieres? ¿Se puede?**: eliges cuántos FPS quieres y cuántas horas de batería, y SweetSpot te dice si es posible
  con lo que ha medido y con qué perfil.
- **Ajustes gráficos de verdad**: edita el archivo de configuración del juego, con copia de seguridad y «Restaurar copia».
- **Proton y opciones de arranque** recomendadas, y aviso si una versión de Proton hace que el juego se cierre.
- **Límite de FPS** mientras juegas (gamescope): fotogramas más regulares y menos consumo.
- **Medición de partidas**: FPS, consumo y temperatura de cada partida, y comparación de perfiles por FPS por vatio.
- **Laboratorio de TDP**: con el juego abierto, baja el TDP paso a paso y encuentra el mínimo que mantiene tu objetivo de FPS.
- **Autonomía estimada** por perfil con tu batería real.
- **Avisos durante la partida**: FPS por debajo del objetivo, temperatura alta o batería que no llegará.
- **Botón en la ficha del juego** con el perfil aplicado.
- **En español e inglés**, según el idioma de Steam.

## Capturas

<table>
  <tr>
    <td align="center"><img src="assets/screenshots/es/profile.png" alt="Perfil" width="200"><br><sub><b>Perfil</b>: qué quieres y si se puede</sub></td>
    <td align="center"><img src="assets/screenshots/es/power.png" alt="Energía" width="200"><br><sub><b>Energía</b>: TDP y autonomía</sub></td>
    <td align="center"><img src="assets/screenshots/es/measure.png" alt="Medir" width="200"><br><sub><b>Medir</b>: partidas y laboratorio</sub></td>
    <td align="center"><img src="assets/screenshots/es/game.png" alt="Juego" width="200"><br><sub><b>Juego</b>: Proton y estabilidad</sub></td>
  </tr>
</table>

<p align="center"><img src="assets/screenshots/es/library.png" alt="Botón en la ficha del juego" width="260"><br>
<sub>Botón en la ficha del juego: perfil aplicado y verificado</sub></p>

## Consolas compatibles

- **ASUS**
  - ROG Ally X: probado a diario.
  - ROG Ally: debería funcionar (misma interfaz de TDP `asus-armoury`), sin probar.
- **Valve**
  - Steam Deck LCD: probado en una unidad real, jugando (Ep I Racer con batería: 60 FPS estables a unos 9 W).
    Steam conserva el control de los vatios: SweetSpot los recomienda y te dice dónde ponerlos en el menú de
    rendimiento de Steam.
  - Steam Deck OLED: debería funcionar igual (pantalla de 90 Hz), sin probar.
- **Otras consolas** (Legion Go, MSI Claw…): en desarrollo. Las recomendaciones, la medición y el límite
  de FPS no dependen del modelo; el control de TDP aún es solo para ASUS.

Requisitos: SteamOS (modo juego) y [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader).

## Instalación

SweetSpot no está en la tienda de Decky: se instala desde las [Releases](https://github.com/Cenadros/sweetspot-decky/releases).

1. En Decky, abre *Ajustes → General* y activa el **Modo desarrollador**.
2. Descarga `sweetspot.zip` de la última versión.
3. En Decky, *Ajustes → Desarrollador → Instalar plugin desde ZIP* y elige el archivo.
4. Abre el menú rápido (botón `···`): SweetSpot tiene su propia pestaña.

## Desinstalación

Decky → *Ajustes → Plugins* → menú de SweetSpot → *Desinstalar*. Si aplicaste ajustes gráficos, usa antes
«Restaurar copia» en cada juego para volver a los tuyos.

Tus datos (partidas, mediciones, copias de ajustes) quedan en `~/homebrew/settings/sweetspot` y `~/homebrew/data/sweetspot`;
bórralos si no vas a volver a instalarlo.

## Permisos

Al arrancar como root, SweetSpot:

1. lanza [`tdp_helper.py`](py_modules/advisor/tdp_helper.py), un ayudante de unas 60 líneas que solo lee y escribe los tres
   límites de potencia (`/sys/class/firmware-attributes/asus-armoury/attributes/ppt_*`), con un número entero de vatios
   y dentro del mínimo y máximo que da el propio sistema;
2. devuelve a tu usuario la propiedad de sus carpetas y **deja de ser root** para todo lo demás: archivos de los juegos,
   configuración de Steam, gamescope.

## Privacidad

SweetSpot no envía datos tuyos a ningún sitio. Solo consulta:

- **ProtonDB** (`protondb.com`), para la valoración de compatibilidad de cada juego;
- el **manifiesto de Ludusavi** (GitHub), para saber dónde guarda cada juego su configuración.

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

## Créditos y licencia

- [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) y su
  [plantilla de plugins](https://github.com/SteamDeckHomebrew/decky-plugin-template) (BSD-3-Clause).
- [Ludusavi Manifest](https://github.com/mtkennerly/ludusavi-manifest) y [ProtonDB](https://www.protondb.com).

SweetSpot se distribuye bajo la licencia [GPL-3.0](LICENSE).
