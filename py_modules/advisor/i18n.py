"""Backend text in the UI language (set by the frontend from Steam's language).

tr(key, **vars) formats with str.format-style {name} placeholders. Spanish is the default.
display_map(profile) returns the Spanish -> English lookup for profile/setting text (empty in Spanish).
"""
import json
from pathlib import Path

_lang = "es"

ES = {
    # Live warnings during a game
    "warn.fps.title": "Media reciente: unos {fps} FPS (objetivo {target})",
    "warn.fps.body": "La media está por debajo del objetivo. Abre SweetSpot en el menú ··· para ver el detalle.",
    "warn.temp.title": "Procesador a {temp} °C",
    "warn.temp.body": "Lleva un rato muy caliente y puede empezar a frenarse. Bajar el TDP unos W o los gráficos lo alivia; revisa que las rejillas no estén tapadas.",
    "warn.bat.title": "Batería al {pct} %",
    "warn.bat.body": "A este ritmo quedan unos {left}.",
    # Errors returned to the UI
    "err.researchDisabled": "La investigación con IA está desactivada (Ajustes avanzados)",
    "err.researchRunning": "Ya se está investigando",
    "err.noSettingsFileKnown": "Aún no conozco el archivo de ajustes de este juego",
    "err.cantReadSettings": "No pude leer el archivo de ajustes",
    "err.unknownPreset": "Preset desconocido: {preset}",
    "err.noVerifiedAdapter": "Este juego no tiene adaptador de ajustes verificado.",
    "err.proposalChanged": "La recomendación ha cambiado desde que la aceptaste. Revísala y vuelve a pulsar Optimizar",
    "err.closeGameToApply": "Cierra el juego antes de aplicar ajustes gráficos.",
    "err.presetNoFiles": "Este preset no cambia archivos.",
    "err.allSetByGame": "El juego pone por su cuenta todos los ajustes de este perfil: no hay nada que escribir.",
    "err.fileMissingOpenOnce": "No existe {name}. Abre el juego una vez y cambia algún ajuste gráfico para que lo cree.",
    "err.prepareFailed": "No se pudo preparar el cambio: {error}",
    "err.noBackups": "No hay copias de seguridad.",
    "err.copyUnusable": "No se puede restaurar esta copia: faltan archivos o la carpeta del juego ya no existe.",
    "err.closeGameToRestore": "Cierra el juego antes de restaurar.",
    "err.restore.moved": "La carpeta de este juego lleva ahora a otro sitio y nada demuestra que sea la misma, aunque sus ajustes coincidan. No se ha cambiado nada y la copia se conserva. Si has movido el juego, ábrelo desde Steam y vuelve a intentarlo.",
    "err.restore.other": "La carpeta de este juego lleva ahora a otro sitio. Steam ya ha abierto ahí el juego, pero su archivo de ajustes no es el que dejó SweetSpot, o el de antes sigue donde estaba. No se ha cambiado nada y la copia se conserva.",
    "err.restore.turned": "El archivo de ajustes, o una carpeta suya, es un enlace que ahora lleva a otro sitio. No se ha cambiado nada y la copia se conserva: podrás restaurarla cuando vuelva a llevar al de antes.",
    "err.write.same_file": "Dos de las rutas de ajustes de este juego llevan al mismo archivo (una carpeta o un archivo enlazado), y un cambio desharía el otro. No se ha cambiado nada.",
    "err.write.permission": "No tengo permiso para escribir en la carpeta de ajustes del juego. No se ha cambiado nada.",
    "err.write.no_space": "No queda espacio suficiente para guardar los ajustes. No se ha cambiado nada.",
    "err.write.file_changed": "El archivo de ajustes ha cambiado justo antes de escribir. No se ha cambiado nada: vuelve a intentarlo.",
    "err.write.busy": "Otro cambio en los ajustes de este juego no ha terminado todavía. No se ha cambiado nada: vuelve a intentarlo en un momento.",
    "err.write.backup_failed": "No se pudo hacer la copia de seguridad, así que no se ha cambiado nada.",
    "err.write.write_failed": "No se pudo escribir el archivo de ajustes. No se ha cambiado nada.",
    "err.write.partial": "La escritura falló a medias y no se pudo dejar todo como estaba. La copia de seguridad se conserva: usa Restaurar mis ajustes.",
    "err.write.interrupted": "Un cambio anterior quedó a medias y no se pudo deshacer. La copia de seguridad se conserva: usa Restaurar mis ajustes, que sí funciona.",
    "err.write.outside": "El archivo de ajustes está fuera de las carpetas de este juego o es compartido con otra instalación, así que no lo modifico.",
    "err.write.identity": "Las opciones de lanzamiento de este acceso directo han cambiado y podrían abrir otro juego. Vuelve a poner las de antes o pulsa «Buscar ahora» en los detalles de su archivo para empezar de nuevo con las actuales: lo anterior se guarda aparte.",
    "err.write.unknownGame": "Ahora no puedo saber qué juego abre este acceso directo, así que no modifico nada.",
    "err.write.shortcutsFile": "El archivo de accesos directos de alguna cuenta de Steam de esta consola está a medias o no se puede leer, así que no sé qué juego abre este y no modifico nada. Steam lo vuelve a escribir al cambiar un acceso directo con esa cuenta.",
    "err.write.template": "El archivo encontrado parece una plantilla, una copia o una partida guardada, no el que usa el juego, así que no lo modifico.",
    "err.write.unexpected": "Error inesperado. Si algo llegó a cambiar, Restaurar vuelve a tu copia.",
    "err.captureUnsupported": "Este juego no permite guardar ajustes.",
    "err.closeGameFirst": "Cierra el juego primero: guarda sus ajustes al salir.",
    "err.fileMissing": "No existe {name}. Abre el juego y cambia algún ajuste gráfico.",
    "err.noSettingsInFile": "No se encontró ningún ajuste gráfico en el archivo.",
    "err.noPrefix": "Este juego aún no tiene prefijo de Proton: ábrelo una vez primero.",
    "err.learnNotStarted": "No se había empezado la detección.",
    "err.learnNothing": "No cambió ningún archivo de ajustes legible. El juego puede guardarlos en la nube o en un formato binario.",
    "err.learnAmbiguous": "Cambiaron varias copias de los mismos ajustes y nada indica cuál usa el juego. No se ha elegido ninguna: prueba a cambiar los gráficos otra vez y cerrar el juego.",
    "err.keyNotFound": "No se encontró {key}",
    "err.sectionMissing": "No existe la sección {section}",
    "err.research.noClaude": "Claude Code no está instalado",
    "err.research.noResponse": "sin respuesta",
    "err.research.noProfile": "La respuesta no traía el perfil",
    "err.research.noValidChanges": "La propuesta no tenía cambios válidos",
    "err.research.staleConsent": "Vuelve a leer y aceptar el aviso de la investigación con IA",
    "err.research.revoked": "Desactivaste la investigación con IA: he descartado su respuesta",
    "err.research.cancelled": "Investigación cancelada: no he guardado nada",
    "err.research.busy": "Ya hay otra investigación en curso; espera a que termine",
    "err.research.changed": "Los ajustes del juego cambiaron desde la vista previa: revisa de nuevo qué se envía",
    "err.research.running": "Hay una investigación en curso: cancélala antes",
    "err.research.cleaning": "Se están borrando propuestas de IA; espera un momento",
    "err.research.notUsed": "Este juego ya tiene un perfil comprobado en el menú del juego: una propuesta de IA no se usaría",
    # Crash / stability reasons
    "crash.unrealReport": "se abrió el informe de errores de Unreal",
    "crash.wineDebugger": "Wine detectó un fallo del programa",
    "crash.windowsReport": "se abrió el informe de errores de Windows",
    "crash.gameReport": "se abrió el informe de errores del juego",
    "crash.unityLog": "Unity registró un cierre por error",
    "crash.unrealLog": "Unreal registró un error crítico",
    "crash.unrealCrashDir": "Unreal guardó un informe de fallo",
    "crash.shortTwice": "se cerró a los {s} s dos veces seguidas",
    # Generated profile texts ({low}/{high}: height of the device's low/native resolution, e.g. 720/1080)
    "engine.unrealCurated": "Unreal Engine · perfil incluido",
    "summary.unreal.bateria": "Unreal: todo en Bajo (texturas Medio), {low}p y 40 FPS para alargar la batería.",
    "summary.unreal.equilibrado": "Unreal: calidad Media, texturas Alto, {high}p con resolución interna al 67 % y 60 FPS.",
    "summary.unreal.rendimiento": "Unreal: Bajo (texturas Alto), {low}p y sin límite de FPS para máxima fluidez.",
    "summary.unreal.calidad": "Unreal: calidad Alta (sombras e iluminación en Medio), {high}p y 45 FPS.",
    "summary.auto": "Perfil automático: {text}.",
    "summary.auto.and": " y ",
    "summary.auto.qualityMin": "calidades al mínimo",
    "summary.auto.qualityLowMed": "calidades bajas-medias",
    "summary.auto.qualityOriginal": "tus calidades originales",
    "summary.auto.lowPower": "modo de bajo consumo",
    "summary.auto.noVsync": "sin VSync",
    "summary.auto.gameSettings": "ajustes del juego",
    "auto.fpsViaSteam": "{fps} (ponlo en el menú de rendimiento de Steam)",
}

EN = {
    "warn.fps.title": "Recent average: about {fps} FPS (target {target})",
    "warn.fps.body": "The average is below the target. Open SweetSpot in the ··· menu for the details.",
    "warn.temp.title": "CPU at {temp} °C",
    "warn.temp.body": "It's been running very hot for a while and may start throttling. Lowering the TDP a few W or the graphics helps; make sure the vents aren't blocked.",
    "warn.bat.title": "Battery at {pct}%",
    "warn.bat.body": "At this rate about {left} left.",
    "err.researchDisabled": "AI research is off (Advanced settings)",
    "err.researchRunning": "Research is already running",
    "err.noSettingsFileKnown": "I don't know this game's settings file yet",
    "err.cantReadSettings": "Couldn't read the settings file",
    "err.unknownPreset": "Unknown preset: {preset}",
    "err.noVerifiedAdapter": "This game has no verified settings adapter.",
    "err.proposalChanged": "The recommendation has changed since you accepted it. Look at it and press Optimize again",
    "err.closeGameToApply": "Close the game before applying graphics settings.",
    "err.presetNoFiles": "This preset doesn't change any files.",
    "err.allSetByGame": "The game sets every setting of this profile itself: nothing to write.",
    "err.fileMissingOpenOnce": "{name} doesn't exist. Open the game once and change a graphics setting so it gets created.",
    "err.prepareFailed": "Couldn't prepare the change: {error}",
    "err.noBackups": "There are no backups.",
    "err.copyUnusable": "This copy can't be restored: files are missing or the game's folder no longer exists.",
    "err.closeGameToRestore": "Close the game before restoring.",
    "err.restore.moved": "This game's folder leads somewhere else now, and nothing shows it's the same one, even if its settings match. Nothing was changed and the backup is kept. If you moved the game, open it from Steam and try again.",
    "err.restore.other": "This game's folder leads somewhere else now. Steam has already opened the game there, but its settings file isn't the one SweetSpot left, or the earlier one is still where it was. Nothing was changed and the backup is kept.",
    "err.restore.turned": "The settings file, or a folder of it, is a link that leads somewhere else now. Nothing was changed and the backup is kept: you can restore it once it leads where it did.",
    "err.write.same_file": "Two of this game's settings paths lead to the same file (a linked folder or file), and one change would undo the other. Nothing was changed.",
    "err.write.permission": "No permission to write in the game's settings folder. Nothing was changed.",
    "err.write.no_space": "Not enough free space to save the settings. Nothing was changed.",
    "err.write.file_changed": "The settings file changed right before writing. Nothing was changed: try again.",
    "err.write.busy": "Another change to this game's settings hasn't finished yet. Nothing was changed: try again in a moment.",
    "err.write.backup_failed": "The backup couldn't be made, so nothing was changed.",
    "err.write.write_failed": "The settings file couldn't be written. Nothing was changed.",
    "err.write.partial": "The write failed halfway and not everything could be put back. The backup is kept: use Restore my settings.",
    "err.write.interrupted": "An earlier change was left halfway and couldn't be undone. The backup is kept: Restore my settings still works.",
    "err.write.outside": "The settings file is outside this game's folders, or shared with another install, so it isn't changed.",
    "err.write.identity": "This shortcut's launch options have changed and may open another game. Put back the earlier ones, or press \"Search now\" in its file details to start over with the current ones: what was there is kept aside.",
    "err.write.unknownGame": "It can't be told now which game this shortcut opens, so nothing is changed.",
    "err.write.shortcutsFile": "The shortcuts file of some Steam account on this console is incomplete or can't be read, so it isn't known which game this one opens and nothing is changed. Steam writes it again when a shortcut is changed with that account.",
    "err.write.template": "The file found looks like a template, a copy or a saved game, not the one the game uses, so it isn't changed.",
    "err.write.unexpected": "Unexpected error. If anything changed, Restore goes back to your copy.",
    "err.captureUnsupported": "This game doesn't support saving settings.",
    "err.closeGameFirst": "Close the game first: it saves its settings on exit.",
    "err.fileMissing": "{name} doesn't exist. Open the game and change a graphics setting.",
    "err.noSettingsInFile": "No graphics settings found in the file.",
    "err.noPrefix": "This game has no Proton prefix yet: open it once first.",
    "err.learnNotStarted": "Detection hadn't been started.",
    "err.learnNothing": "No readable settings file changed. The game may store them in the cloud or in a binary format.",
    "err.learnAmbiguous": "Several copies of the same settings changed and nothing shows which one the game uses. None was chosen: try changing the graphics again and closing the game.",
    "err.keyNotFound": "{key} not found",
    "err.sectionMissing": "Section {section} doesn't exist",
    "err.research.noClaude": "Claude Code isn't installed",
    "err.research.noResponse": "no response",
    "err.research.noProfile": "The response didn't include the profile",
    "err.research.noValidChanges": "The proposal had no valid changes",
    "err.research.staleConsent": "Read and accept the AI research notice again",
    "err.research.revoked": "You turned AI research off: its answer was dropped",
    "err.research.cancelled": "Research cancelled: nothing was saved",
    "err.research.busy": "Another research is in progress; wait for it to finish",
    "err.research.changed": "The game's settings changed since the preview: check again what is sent",
    "err.research.running": "A research is in progress: cancel it first",
    "err.research.cleaning": "AI proposals are being deleted; wait a moment",
    "err.research.notUsed": "This game already has a profile checked in the game's menu: an AI proposal wouldn't be used",
    "crash.unrealReport": "the Unreal crash reporter opened",
    "crash.wineDebugger": "Wine detected a program crash",
    "crash.windowsReport": "the Windows error reporter opened",
    "crash.gameReport": "the game's crash reporter opened",
    "crash.unityLog": "Unity logged a crash",
    "crash.unrealLog": "Unreal logged a critical error",
    "crash.unrealCrashDir": "Unreal saved a crash report",
    "crash.shortTwice": "closed after {s} s twice in a row",
    "engine.unrealCurated": "Unreal Engine · included profile",
    "summary.unreal.bateria": "Unreal: everything Low (textures Medium), {low}p and 40 FPS to stretch battery life.",
    "summary.unreal.equilibrado": "Unreal: Medium quality, textures High, {high}p with 67% internal resolution and 60 FPS.",
    "summary.unreal.rendimiento": "Unreal: Low (textures High), {low}p and no FPS limit for maximum smoothness.",
    "summary.unreal.calidad": "Unreal: High quality (shadows and lighting Medium), {high}p and 45 FPS.",
    "summary.auto": "Automatic profile: {text}.",
    "summary.auto.and": " and ",
    "summary.auto.qualityMin": "lowest quality",
    "summary.auto.qualityLowMed": "low-medium quality",
    "summary.auto.qualityOriginal": "your original quality",
    "summary.auto.lowPower": "low power mode",
    "summary.auto.noVsync": "no VSync",
    "summary.auto.gameSettings": "game settings",
    "auto.fpsViaSteam": "{fps} (set it in Steam's performance menu)",
}

assert set(ES) == set(EN), f"i18n key mismatch: {sorted(set(ES) ^ set(EN))}"


def set_lang(lang: str) -> str:
    global _lang
    _lang = lang if lang in ("es", "en") else "en"
    return _lang


def get_lang() -> str:
    return _lang


def tr(key: str, /, **vars) -> str:
    s = (EN if _lang == "en" else ES).get(key) or ES.get(key) or key
    if vars:
        try:
            return s.format(**vars)
        except (KeyError, IndexError, ValueError):
            return s
    return s


# ----- Display lookup for Spanish profile/setting text (kept Spanish internally; translated at render)
GLOBAL_EN = Path(__file__).parent / "data" / "i18n_en.json"
_global_en = None


def _global_map() -> dict:
    global _global_en
    if _global_en is None:
        try:
            data = json.loads(GLOBAL_EN.read_text(encoding="utf-8"))
            _global_en = {str(k): str(v) for k, v in data.items() if isinstance(v, str)} if isinstance(data, dict) else {}
        except (OSError, ValueError):
            _global_en = {}
    return _global_en


def display_map(profile) -> dict:
    """Spanish -> UI-language map for a profile: global map overlaid with the profile's own "i18n.en"."""
    if _lang != "en":
        return {}
    own = ((profile or {}).get("i18n") or {}) if isinstance(profile, dict) else {}
    own = own.get("en") if isinstance(own, dict) else None
    out = dict(_global_map())
    if isinstance(own, dict):
        out.update({str(k): str(v) for k, v in own.items() if isinstance(v, str)})
    return out


def tx(s, m: dict):
    """Display text of s through map m (unchanged if not mapped)."""
    return m.get(s, s) if isinstance(s, str) else s
