# Ally Advisor

Plugin de [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) para la **ASUS ROG Ally / Ally X con SteamOS**.
Te dice, juego a juego, qué configuración usar y la aplica con un clic. Nunca cambia nada por su cuenta: todo son
sugerencias hasta que pulsas «Optimizar».

## Qué hace

- **Perfiles por juego**: Batería, Equilibrado, Rendimiento y Calidad. Cada uno con ajustes gráficos, TDP y objetivo de FPS.
- **Ajustes gráficos**: edita el archivo de configuración del juego (con copia de seguridad y «Restaurar copia»).
- **Proton y opciones de arranque** recomendadas.
- **Objetivo**: eliges cuántos FPS quieres (y cuántas horas de batería) y te dice si es posible con lo que ha medido.
- **Límite de FPS** mientras juegas (gamescope).
- **Medición**: registra tus partidas (FPS, consumo, temperatura) y compara perfiles por FPS por vatio.
- **Laboratorio**: con el juego abierto, busca el TDP más bajo que mantiene tu objetivo de FPS.
- **Avisos durante la partida**: FPS por debajo del objetivo, temperatura alta, batería que no llegará.

## Panel de Control

Ally Advisor se complementa con el plugin **Panel de Control**, pero no lo necesita:

| | Con Panel de Control | Sin Panel de Control |
|---|---|---|
| TDP por juego | Lo guarda en Panel (Panel manda) | Lo aplica Ally Advisor y lo devuelve al cerrar el juego |
| Auto-TDP | Sí (de Panel) | No |
| FPS | Lector propio (gamescope) | Lector propio (gamescope) |

Ally Advisor nunca escribe el TDP si Panel de Control está activo, y no pisa un TDP que hayas puesto a mano en Panel.

## Permisos

El plugin pide a Decky ejecutarse como root **solo** para poder cambiar el TDP sin Panel de Control. Al arrancar:

1. lanza `py_modules/advisor/tdp_helper.py`, un ayudante mínimo que únicamente escribe los tres límites de potencia
   de la Ally (`/sys/class/firmware-attributes/asus-armoury/attributes/ppt_*`), con un número entero de vatios
   dentro del rango que da el propio sistema;
2. vuelve inmediatamente al usuario normal para todo lo demás (archivos de juegos, Steam, gamescope).

## Instalación

Desde Decky: *Ajustes → Desarrollador → Instalar plugin desde ZIP* con el zip de
[Releases](https://github.com/Cenadros/ally-advisor/releases).

## Desarrollo

```bash
pnpm i
pnpm run build
bash scripts/package.sh   # crea out/ally-advisor.zip
```

`scripts/actualizar.sh` compila e instala en la consola (necesita Steam con depuración CEF en el puerto 8080).

## Licencia

GPL-3.0. Basado en [decky-plugin-template](https://github.com/SteamDeckHomebrew/decky-plugin-template) (BSD-3-Clause).
