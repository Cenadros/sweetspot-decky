#!/usr/bin/env python3
"""Draws block 06's screens (docs/design/b06/SCREENS.md): static mock-ups with made-up games. None of this is in the plugin.

    python3 docs/design/b06/screens/build.py [chrome command]

Writes the pages in a temporary folder and takes one picture of each with a headless browser of its own (new profile, no network), next to
this file. Panel: 320 x 508, the Quick Access column in the smallest window measured (docs/design/u3/V1.md: 854 x 508). Dialogs: that whole
window, with Steam's bar at its foot. Colours and sizes are those of the panel's own styles (src/index.tsx)."""
import html
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSS = """
*{box-sizing:border-box}body{margin:0;background:#0e141b;color:#dcdedf;font:13px/1.4 'Noto Sans',sans-serif;overflow:hidden}
.panel{width:320px;height:508px;display:flex;flex-direction:column;background:#0f1319;position:relative}
.top{height:30px;padding:7px 12px 0;font-size:12px;font-weight:700;color:#fff}
.body{flex:1;overflow:hidden;padding:0 10px;display:flex;flex-direction:column;gap:8px;position:relative}
.foot{height:26px;background:#171a22;display:flex;gap:14px;align-items:center;padding:0 12px;font-size:11px;color:#b8bcbf}
.foot b,.mfoot b{display:inline-block;min-width:16px;height:16px;line-height:16px;border-radius:8px;background:#dcdedf;color:#171a22;font-size:10px;text-align:center;margin-right:4px;padding:0 4px}
.tabs{display:flex;gap:2px;background:#1a1d23;border-radius:8px;padding:3px;flex:none}
.tab{flex:1;text-align:center;font-size:12px;font-weight:600;color:#8b929a;padding:5px 0;border-radius:6px}.tab.on{background:#3d4450;color:#fff}
.head{display:flex;align-items:center;gap:8px;flex:none}.head b{font-size:15px;color:#fff;flex:1}
.chip{white-space:nowrap;font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:#2a2f38;color:#c7cbd1}
.info{background:#16334d;color:#8cc8ff}.ok{background:#17322a;color:#6fdcae;border:1px solid #6fdcae}.warn{background:#3a2a18;color:#f0b35a}.bad{background:#3a1d1d;color:#ff8f8f}
.no{background:#3a2a18;color:#f0b35a;border:1px solid #f0b35a}.hint{background:transparent;color:#d6c7f7;border:1px dashed #a995d8}
.card{background:#23262e;border-radius:10px;padding:10px 12px 12px;display:flex;flex-direction:column;gap:7px;border:1px solid transparent}
.card.c-info{border-color:#1a9fff}.card.c-ok{border-color:#6fdcae}.card.c-warn{border-color:#f0b35a}.card.c-hint{border:1px dashed #a995d8}
.t{display:flex;gap:8px;align-items:flex-start;justify-content:space-between}.t b{color:#fff;font-size:14px;line-height:1.25}
.p{font-size:12.5px;color:#d5d9df}.d{font-size:11.5px;color:#a9b0b8}
.btn{min-height:36px;border-radius:3px;background:#3d4450;color:#fff;display:flex;align-items:center;justify-content:center;font-size:13px;text-align:center;padding:4px 8px}
.btn.pri{background:#1a9fff;font-weight:700}.btn.off{background:#2a2f38;color:#8b929a}
.btn.f{background:#fff;color:#0e141b;outline:2px solid #fff;outline-offset:2px;font-weight:700}
.row{display:grid;grid-template-columns:1fr auto;gap:3px 10px;font-size:12.5px}.row span:nth-child(2n){text-align:right;font-weight:600;color:#fff}
.cmp{display:grid;grid-template-columns:1fr auto auto;gap:3px 12px;font-size:12.5px}.cmp i{font-style:normal;font-size:11px;color:#a9b0b8}.cmp>*:nth-child(3n),.cmp>*:nth-child(3n+2){text-align:right;font-weight:600}.cmp i{font-weight:400!important}
.dots{display:flex;gap:5px;align-items:center;font-size:12px;color:#c7cbd1}.dots u{width:12px;height:12px;border-radius:50%;border:2px solid #8cc8ff}.dots u.y{background:#8cc8ff}
.fbox{outline:2px solid #fff;outline-offset:3px;border-radius:6px;margin:4px 0 6px;padding:0 3px}.field.fbox{padding:9px 10px;margin-top:7px}
.more{position:absolute;left:0;right:0;bottom:0;height:22px;background:linear-gradient(transparent,#0f1319 70%);text-align:center;font-size:11px;color:#a9b0b8;line-height:26px}
.win{width:854px;height:508px;display:flex;align-items:center;justify-content:center;padding-bottom:34px;position:relative}
.modal{width:600px;max-height:460px;background:#23262e;border-radius:4px;padding:16px 20px;display:flex;flex-direction:column;gap:10px}
.modal h1{font-size:17px;margin:0;color:#fff}.modal .p{font-size:13px}.modal .d{font-size:12px}
.mfoot{position:absolute;left:0;right:0;bottom:0;height:34px;background:#171a22;display:flex;gap:18px;justify-content:flex-end;align-items:center;padding:0 20px;font-size:12px;color:#b8bcbf}
.two{display:grid;grid-template-columns:1fr 1fr;gap:8px}.opt{border:1px solid #3d4450;border-radius:6px;padding:8px 10px;display:flex;flex-direction:column;gap:3px;font-size:12px;color:#c7cbd1}.opt b{color:#fff;font-size:13px}
.opt.on{border-color:#1a9fff;background:#16334d}.opt.f{outline:2px solid #fff;outline-offset:2px}
ol{margin:0;padding-left:18px}ol li{margin:2px 0}.field{background:#171a22;border-radius:3px;padding:9px 10px;font-size:13px;color:#fff}
table{border-collapse:collapse;font-size:12px;width:100%}td,th{text-align:left;padding:3px 8px 3px 0;border-top:1px solid #2f333c;vertical-align:top}td:first-child{white-space:nowrap}td{padding-top:5px;padding-bottom:5px}.ref table{margin-top:10px}th{color:#a9b0b8;font-weight:500;border:0}
.ref{width:854px;height:508px;padding:18px 22px;display:grid;grid-template-columns:1fr 1fr;gap:20px}.ref h2{font-size:15px;color:#fff;margin:0 0 8px}
"""
LANG = 0


def L(es: str, en: str) -> str:
    return html.escape((es, en)[LANG], quote=False).replace("*b*", "<b style='color:#fff'>").replace("*/b*", "</b>")


def btn(text: str, kind: str = "", focus: bool = False) -> str:
    return f"<div class='btn {kind}{' f' if focus else ''}'>{text}</div>"


def card(title: str, *body: str, chip: str = "", kind: str = "") -> str:
    return f"<div class='card {kind}'><div class='t'><b>{title}</b>{chip}</div>{''.join(body)}</div>"


def P(es, en, focus=False):
    return f"<div class='p{' fbox' if focus else ''}'>{L(es, en)}</div>"


def D(es, en):
    return f"<div class='d'>{L(es, en)}</div>"


def chip(kind, es, en):
    return f"<span class='chip {kind}'>{L(es, en)}</span>"


def dots(n, of, es, en):
    return f"<div class='dots'>{'<u class=y></u>' * n}{'<u></u>' * (of - n)}<span>{L(es, en)}</span></div>"


def figures(inner, focus=True):
    """The figures of both sides: with the focus, A opens the sessions they come from (10)."""
    return f"<div class='{'fbox' if focus else ''}'>{inner}</div>"


READ = lambda: (("A", L("Ver partidas", "See sessions")), ("✚", L("Opciones", "Options")), ("B", L("Salir", "Leave")))  # noqa: E731
DOWN = lambda: (("✚", L("Bajar a las opciones", "Down to the options")), ("B", L("Salir", "Leave")))  # noqa: E731


def cmp_(*rows):
    head = (L("", ""), f"<i>{L('Alta (antes)', 'High (before)')}</i>", f"<i>{L('Media (prueba)', 'Medium (test)')}</i>")
    return "<div class='cmp'>" + "".join(f"<span>{c}</span>" for r in (head, *rows) for c in r) + "</div>"


def panel(game, state, *cards, tab=0, more=False, keys=None):
    tabs = "".join(f"<div class='tab{' on' if i == tab else ''}'>{x}</div>" for i, x in enumerate((L("Optimizar", "Optimize"), L("Medir", "Measure"), L("Compatibilidad", "Compatibility"))))
    keys = keys or (("A", L("Elegir", "Select")), ("B", L("Salir", "Leave")))
    return (f"<div class='panel'><div class='top'>SweetSpot</div><div class='body'><div class='tabs'>{tabs}</div><div class='head'><b>{game}</b>{state}</div>{''.join(cards)}"
            f"{'<div class=more>▼ ' + L('sigue debajo', 'more below') + '</div>' if more else ''}</div><div class='foot'>{''.join(f'<span><b>{k}</b>{v}</span>' for k, v in keys)}</div></div>")


def modal(title, *body, keys=None):
    keys = keys or (("A", L("Elegir", "Select")), ("B", L("Cancelar", "Cancel")))
    return f"<div class='win'><div class='modal'><h1>{title}</h1>{''.join(body)}</div><div class='mfoot'>{''.join(f'<span><b>{k}</b>{v}</span>' for k, v in keys)}</div></div>"


def two(a, b):
    return f"<div class='two'>{a}{b}</div>"


def screens() -> dict:
    applied = chip("info", "Aplicado", "Applied")
    test_ = lambda n: chip("info", "Prueba en marcha", "Test going on")  # noqa: E731
    over = chip("info", "Prueba terminada", "Test over")
    stop = L("Terminar la prueba…", "End the test…")
    detail = L("Ver partidas y motivos", "See sessions and reasons")
    back, keep, mine = L("Volver a Alta", "Go back to High"), L("Conservar Media", "Keep Medium"), L("Dejarla en Media por mi cuenta", "Leave it at Medium myself")
    held = lambda a, b: (L("¿Llega a 60?", "Holds 60?"), a, b)  # noqa: E731
    no60, yes = L("no", "no"), L("sí", "yes")
    free = lambda es, en: ("Ya puedo proponerte otros cambios. Con " + es + " aún sin decidir, quizá no aprenda de lo que juegues.", "I can suggest other changes again. With " + en + " still undecided, I may not learn from what you play.")  # noqa: E731
    at_medium = free("Sombras", "Shadows")
    out = {}
    out["01-offer"] = panel("Hollow Lands", applied, card(
        L("¿Probamos si bajar las sombras ayuda?", "Shall we see if lower shadows help?"),
        P("En tus 2 últimas partidas la gráfica iba al máximo y te quedaste en *b*52 de 60 FPS*/b*.", "In your last 2 sessions the GPU was maxed out and you got *b*52 of 60 FPS*/b*."),
        f"<div class='row'><span>{L('Sombras', 'Shadows')}</span><span>{L('Alta → Media', 'High → Medium')}</span></div>",
        P("No sé aún cuánto da en este juego. Se compara jugando como siempre.", "I don't know yet what it gives in this game. It's compared by playing as usual."),
        btn(L("Ver en qué consiste", "See what it takes"), "pri", True), btn(L("Aplicarlo sin comparar…", "Apply it without comparing…")), btn(L("Ahora no", "Not now")),
        D("Con «Ahora no» no cambia nada, y no insisto con este cambio. Puedes pedirlo más abajo, en «Pruebas de este juego».", "With “Not now” nothing changes, and I won't insist on this change. You can ask for it further down, in “This game's tests”."),
        chip=chip("", "Opcional", "Optional"), kind="c-info"))
    out["02-offer-after-a-hint"] = panel("Hollow Lands", applied, card(
        L("¿Repetimos la prueba de las sombras?", "Shall we try the shadows again?"),
        P("La otra vez *b*parecía*/b* que Media ayudaba, pero no se sabía si jugaste en el mismo lugar.", "Last time Medium *b*seemed*/b* to help, but nobody knew if you played in the same place."),
        f"<div class='row'><span>{L('Sombras', 'Shadows')}</span><span>{L('Alta → Media', 'High → Medium')}</span></div>",
        P("Para confirmarlo hay que jugar en un mismo lugar.", "To confirm it you have to play in one same place."),
        btn(L("Ver en qué consiste", "See what it takes"), "pri", True), btn(L("Ahora no", "Not now")),
        D("Sale porque pediste repetirla.", "It's here because you asked to repeat it."),
        chip=chip("hint", "Indicio", "Hint"), kind="c-info"))

    def how(place):
        after = L("*b*Después:*/b* 2 partidas con el cambio, y una tercera si no coinciden o si falta algún «sí».", "*b*After:*/b* 2 sessions with the change, and a third if they don't agree or a “yes” is missing.") if place \
            else L("*b*Después:*/b* 3 partidas con el cambio. Sin un lugar, 2 no bastan aunque coincidan.", "*b*After:*/b* 3 sessions with the change. With no place, 2 aren't enough even if they agree.")
        return ("<ol class='p'><li>" + L("*b*Antes:*/b* 2 partidas con las sombras en Alta.", "*b*Before:*/b* 2 sessions with shadows at High.") + "</li><li>" + L("Pulsas tú *b*Aplicar*/b*: Sombras en Media. Nada más.", "You press *b*Apply*/b*: shadows at Medium. Nothing else.") + "</li><li>" + after + "</li></ol>")
    not_ = D("No cambiaré la potencia ni los FPS; si cambian, la prueba espera. No propondré otros cambios, pero sigo midiendo y aviso si va peor. Termínala cuando quieras; sin avances en 14 días, acaba sola.",
             "I won't change power or FPS; if they change, the test waits. I won't propose other changes, but I go on measuring and say if it gets worse. End it whenever you like; with no progress in 14 days it ends by itself.")

    def accept(place):
        a = f"<div class='opt{'' if place else ' on'}'><b>{'○' if place else '◉'} {L('Juego donde quiera', 'I play wherever')}</b>{L('Más cómodo: ya tienes las 2 de antes. Pero nunca lo confirma, solo da un indicio.', 'Easier: you already have the 2 before. But it never confirms it, it only gives a hint.')}</div>"
        b = f"<div class='opt{' on' if place else ''}{'' if place else ''}'><b>{'◉' if place else '○'} {L('Siempre en el mismo lugar', 'Always in the same place')}</b>{L('Más fiable: puede confirmarlo. Las 2 de antes se juegan de nuevo.', 'More reliable: it can confirm it. The 2 before are played again.')}</div>"
        return two(a, b)
    out["03-accept"] = modal(L("Probar Sombras: Alta → Media", "Try Shadows: High → Medium"), how(False), not_, accept(False),
                             two(btn(L("Atrás", "Back"), focus=True), btn(L("Empezar la prueba", "Start the test"), "pri")), keys=(("✚", L("Moverse", "Move")), ("A", L("Elegir", "Select")), ("B", L("Atrás", "Back"))))
    out["04-accept-with-a-place"] = modal(L("Probar Sombras: Alta → Media", "Try Shadows: High → Medium"), how(True), not_, accept(True),
                                          f"<div><div class='d'>{L('¿Qué lugar? Con tus palabras, para reconocerlo.', 'Which place? In your words, so you recognise it.')}</div><div class='field fbox'>{L('El puerto, misma ruta', 'The harbour, same route')}</div></div>",
                                          D("Te lo preguntaré tras cada partida. Para confirmarlo hace falta un sí en todas; si no, quedará en indicio. El nombre no sale de esta consola.",
                                            "I'll ask after each session. It can only be confirmed if you answer yes every time; if not, it'll be a hint. The name doesn't leave this console."),
                                          two(btn(L("Atrás", "Back")), btn(L("Empezar la prueba", "Start the test"), "pri")), keys=(("✚", L("Moverse", "Move")), ("A", L("Escribir", "Type")), ("B", L("Atrás", "Back"))))
    out["05-before"] = panel("Hollow Lands", test_(1), card(
        L("Paso 1 de 2 · Antes del cambio", "Step 1 of 2 · Before the change"), dots(1, 2, "1 de 2 partidas en Alta", "1 of 2 sessions at High"),
        f"<div class='row'><span>FPS</span><span>{L('51 de 60: no llega', '51 of 60: not held')}</span></div>",
        P("*b*Qué toca:*/b* juega otra vez en «El puerto, misma ruta» con todo como está.", "*b*What's next:*/b* play again at “The harbour, same route” with everything as it is."),
        P("No he cambiado nada del juego.", "I haven't changed anything in the game."),
        btn(detail, focus=True), btn(stop),
        D("Sin avances, acaba sola en 12 días.", "With no progress, it ends by itself in 12 days."), kind="c-info"))
    out["06-was-it-there"] = panel("Hollow Lands", test_(1), card(
        L("¿Jugaste en «El puerto, misma ruta»?", "Did you play at “The harbour, same route”?"),
        f"<div class='row fbox'><span>{L('Hoy, 18:05', 'Today, 18:05')}</span><span>24 min</span><span>{L('FPS (mediana)', 'FPS (median)')}</span><span>53</span></div>",
        btn(L("Sí, en ese lugar", "Yes, in that place")), btn(L("No, en otro sitio", "No, somewhere else")), btn(L("No me acuerdo", "I don't remember")),
        D("Si no fue ahí, o jugaste en varios sitios, la partida también cuenta, pero el resultado será solo un indicio.", "If it wasn't there, or you played in several places, the session counts too, but the result will only be a hint."), kind="c-info"),
        keys=(("✚", L("Bajar a las respuestas", "Down to the answers")), ("B", L("Salir", "Leave"))))
    out["07-ready-to-apply"] = panel("Hollow Lands", test_(1), card(
        L("Ya puedes aplicar el cambio", "You can apply the change now"), dots(2, 2, "2 de 2 partidas en Alta: 52 de 60 FPS", "2 of 2 sessions at High: 52 of 60 FPS"),
        f"<div class='row fbox'><span>{L('Sombras', 'Shadows')}</span><span>{L('Alta → Media', 'High → Medium')}</span><span>{L('Lo demás', 'All the rest')}</span><span>{L('no se toca', 'untouched')}</span></div>",
        btn(L("Aplicar Sombras: Media", "Apply Shadows: Medium"), "pri"), btn(detail), btn(stop),
        D("Guardo que estaba en Alta para poder volver. Con el juego abierto, se aplica al cerrarlo.", "I note it was at High so you can go back. With the game open, it's applied when you close it."), kind="c-info"), keys=DOWN())
    out["08-waiting-to-close"] = panel("Hollow Lands", test_(1), card(
        L("Se aplicará al cerrar el juego", "It'll be applied when you close the game"),
        f"<div class='row fbox'><span>{L('Sombras ahora', 'Shadows now')}</span><span>{L('Alta', 'High')}</span><span>{L('Al cerrar', 'On closing')}</span><span>{L('Media', 'Medium')}</span></div>",
        P("Aún no está puesto: esta partida no cuenta para el paso 2.", "It isn't on yet: this session doesn't count for step 2."),
        btn(L("Todavía no (la prueba sigue)", "Not yet (the test goes on)")), btn(stop),
        D("Diré que está puesto cuando lo compruebe en el archivo del juego.", "I'll say it's on once I've checked it in the game's file."), kind="c-info"), keys=DOWN())
    out["09-after"] = panel("Hollow Lands", test_(2), card(
        L("Paso 2 de 2 · Con el cambio puesto", "Step 2 of 2 · With the change on"), dots(1, 2, "1 de 2 partidas en Media", "1 of 2 sessions at Medium"),
        cmp_((L("Partidas", "Sessions"), "2", "1"), (L("FPS (mediana)", "FPS (median)"), "52", "57"), held(no60, no60), (L("Consumo APU", "APU draw"), "14,8 W" if not LANG else "14.8 W", "14,7 W" if not LANG else "14.7 W")),
        P("Con una partida no concluyo nada. *b*Qué toca:*/b* otra en el mismo lugar.", "I conclude nothing from one session. *b*What's next:*/b* another in the same place."),
        btn(detail, focus=True), btn(stop),
        D("Hasta que acabe no propongo otros cambios de gráficos ni de vatios. Sigo midiendo, y aviso si va peor.", "Until it ends I won't suggest other graphics or power changes. I keep measuring, and tell you if it gets worse."), kind="c-info"))
    no = L("no cuenta", "doesn't count")
    out["10-sessions-and-reasons"] = modal(L("Partidas de la prueba", "The test's sessions"), "<table><tr><th>" + "</th><th>".join((L("Partida", "Session"), L("Sombras", "Shadows"), "FPS", L("Lugar", "Place"), L("¿Cuenta?", "Counts?"))) + "</th></tr>" + "".join(
        "<tr><td>" + "</td><td>".join(r) + "</td></tr>" for r in (
            (L("18 dic, 21:10 · 31 min", "18 Dec, 21:10 · 31 min"), L("Alta", "High"), "51", L("sí", "yes"), L("sí", "yes")), (L("19 dic, 18:05 · 24 min", "19 Dec, 18:05 · 24 min"), L("Alta", "High"), "53", L("sí", "yes"), L("sí", "yes")),
            (L("20 dic, 17:40 · 26 min", "20 Dec, 17:40 · 26 min"), L("Media", "Medium"), "57", L("sí", "yes"), L("sí", "yes")),
            (L("20 dic, 19:00 · 22 min", "20 Dec, 19:00 · 22 min"), L("Media", "Medium"), "49", "—", f"<b style='color:#f0b35a'>▲ {no}</b>: " + L("jugaste con 12 W y la prueba va a 15 W", "you played at 12 W and the test is at 15 W")),
            (L("21 dic, 16:20 · 6 min", "21 Dec, 16:20 · 6 min"), L("Media", "Medium"), "55", "—", f"<b style='color:#f0b35a'>▲ {no}</b>: " + L("demasiado corta para medir bien", "too short to be measured well")))) + "</table>",
        D("FPS: la mediana, con la mitad del tiempo por encima y la mitad por debajo. Las que no cuentan siguen en tu historial, y ninguna se descarta por su resultado. Las de menos de 5 minutos no se apuntan.", "FPS: the median, with half the time above it and half below. Those that don't count stay in your history, and none is excluded because of its result. Under 5 minutes they aren't noted."), btn(L("Cerrar", "Close"), focus=True), keys=(("A", L("Cerrar", "Close")), ("B", L("Cerrar", "Close"))))
    out["11-paused"] = panel("Hollow Lands", chip("warn", "Prueba en pausa", "Test paused"), card(
        L("La prueba te espera", "The test is waiting for you"),
        f"<div class='row'><span>{L('Límite (vatios) ahora', 'Power limit now')}</span><span>12 W</span><span>{L('En la prueba', 'In the test')}</span><span>15 W</span><span>{L('Última partida', 'Last session')}</span><span>{L('49 de 60 FPS: no llega', '49 of 60 FPS: not held')}</span></div>",
        P("Con otro límite no se puede comparar. No lo he cambiado ni lo voy a cambiar.", "With another limit it can't be compared. I haven't changed it and I won't."),
        P("*b*Para seguir:*/b* pon 15 W otra vez donde lo cambiaste. Lo ya jugado está guardado.", "*b*To go on:*/b* set 15 W again where you changed it. What you've played is kept."),
        btn(detail, focus=True), btn(stop),
        D("El plazo no se para: acaba sola en 9 días.", "Its time doesn't stop: it ends by itself in 9 days."), chip=chip("warn", "▲ 12 W", "▲ 12 W"), kind="c-warn"))
    out["12-power-control-unseen"] = panel("Lumen Drift", test_(1), card(
        L("La última partida no cuenta", "The last session doesn't count"),
        P("No sé con qué límite de potencia la jugaste: lo pone otro plugin, Panel de Control, y no llegué a verlo.", "I don't know which power limit you played it with: another plugin, Power Control, sets it and I didn't get to see it."),
        P("*b*Qué hacer:*/b* abre SweetSpot con el juego en marcha, al empezar y antes de cerrarlo.", "*b*What to do:*/b* open SweetSpot with the game running, at the start and before closing it."),
        dots(1, 2, "1 de 2 partidas en Alta: 48 de 60 FPS", "1 of 2 sessions at High: 48 of 60 FPS"), btn(detail, focus=True), btn(stop),
        D("La partida sigue en tu historial.", "The session stays in your history."), chip=chip("warn", "▲ No cuenta", "▲ Not counted"), kind="c-warn"))
    out["13-confirmed"] = panel("Hollow Lands", over, card(
        L("Bajar las sombras ayuda aquí", "Lower shadows help here"),
        figures(cmp_((L("FPS (mediana)", "FPS (median)"), "52", "57"), held(no60, no60), (L("Consumo APU", "APU draw"), "14,8 W" if not LANG else "14.8 W", "14,7 W" if not LANG else "14.7 W"), (L("Partidas", "Sessions"), "2", "2"))),
        P("Todas en «El puerto, misma ruta». Aún no llegas a 60, pero estás más cerca.", "All at “The harbour, same route”. You're not at 60 yet, but closer."),
        btn(keep, "pri"), btn(back),
        D("Si la conservas, Media será lo recomendado aquí. " + at_medium[0], "If you keep it, Medium will be what's recommended here. " + at_medium[1]), chip=chip("ok", "✔ Confirmado", "✔ Confirmed"), kind="c-ok"), keys=READ())
    out["14-hint"] = panel("Hollow Lands", over, card(
        L("Parece que ayuda", "It seems to help"),
        figures(cmp_((L("FPS (mediana)", "FPS (median)"), "52", "57"), held(no60, no60), (L("Partidas", "Sessions"), "2", "3"))),
        P("Sin confirmar: quizá no fue siempre el mismo lugar, y la diferencia viene de ahí.", "Not confirmed: maybe it wasn't always the same place, and that's the difference."),
        btn(back), btn(L("Volver a Alta y preparar otra prueba", "Go back to High and set up another test")), btn(mine),
        D(*at_medium),
        chip=chip("hint", "Indicio", "Hint"), kind="c-hint"), keys=READ())
    out["15-time-is-up"] = panel("Hollow Lands", over, card(
        L("Se acabó el plazo", "Time is up"),
        P("Pasaron 14 días sin una partida que contara. Quedó en *b*2 antes y 1 después*/b*: no basta ni para un indicio.", "14 days went by with no session that counted. It stopped at *b*2 before and 1 after*/b*: not enough even for a hint.", True),
        P("No he cambiado nada: Sombras sigue en Media. Última partida: 57 de 60 FPS, no llega.", "I changed nothing: Shadows are still at Medium. Last session: 57 of 60 FPS, not held."),
        btn(back), btn(mine),
        D(*at_medium), kind="c-warn"), keys=READ())
    out["16-not-worth-it"] = panel("Night Watch", over, card(
        L("No ayuda aquí", "No help here"),
        figures(cmp_((L("FPS (mediana)", "FPS (median)"), "52", "52"), held(no60, no60), (L("Consumo APU", "APU draw"), "14,9 W" if not LANG else "14.9 W", "14,8 W" if not LANG else "14.8 W"), (L("Partidas", "Sessions"), "2", "2"))),
        P("Con sombras más bajas pierdes imagen y no ganas nada que se pueda medir.", "With lower shadows you lose image and gain nothing that can be measured."),
        btn(back, "pri"), btn(mine),
        D("No vuelvo por mi cuenta. " + at_medium[0], "I don't go back by myself. " + at_medium[1]), chip=chip("no", "▲ Confirmado", "▲ Confirmed"), kind="c-warn"), keys=READ())
    raised = "<div class='cmp'>" + "".join(f"<span>{c}</span>" for c in ("", f"<i>{L('Medios (antes)', 'Medium (before)')}</i>", f"<i>{L('Altos (prueba)', 'High (test)')}</i>", L("FPS (mediana)", "FPS (median)"), "60", "59", L("¿Llega a 60?", "Holds 60?"), L("sí", "yes"),
                                                                       f"<span style='color:#f0b35a'>▲ {no60}</span>", L("Partidas", "Sessions"), "2", "2")) + "</div>"
    out["17-more-image-target-lost"] = panel("Nimbus Run", over, card(
        L("Con más reflejos ya no va fluido", "More reflections: not smooth"), figures(raised),
        P("Los FPS casi no cambian, pero da tirones. Más imagen solo compensa si el juego sigue llegando a tu objetivo.", "The FPS hardly change, but it stutters. More image is only worth it if the game still holds your target."),
        btn(L("Volver a Medios", "Go back to Medium"), "pri"), btn(L("Dejarlos en Altos por mi cuenta", "Leave them at High myself")),
        D(*free("Reflejos", "Reflections")),
        chip=chip("no", "▲ Confirmado: va peor", "▲ Confirmed: worse"), kind="c-warn"), keys=READ())
    out["18-go-back"] = modal(L("¿Volver a Sombras: Alta?", "Go back to Shadows: High?"),
                              P("Es como estaba antes de aplicar el cambio, el 19 de diciembre.", "It's how it was before the change was applied, on 19 December."),
                              f"<div class='row'><span>{L('Sombras', 'Shadows')}</span><span>{L('Media → Alta', 'Medium → High')}</span><span>{L('Texturas, reflejos y lo demás', 'Textures, reflections and the rest')}</span><span>{L('como lo tienes ahora', 'as you have it now')}</span><span>{L('Potencia y FPS', 'Power and FPS')}</span><span>{L('no se tocan', 'untouched')}</span></div>",
                              D("Con el juego abierto, se hace al cerrarlo. Con Alta otra vez puesta, sus partidas vuelven a servirme para aprender.", "With the game open, it's done when you close it. With High on again, I can learn from its sessions again."),
                              two(btn(L("Cancelar", "Cancel"), focus=True), btn(back, "pri")))
    out["19-you-changed-it"] = panel("Hollow Lands", over, card(
        L("La prueba ha terminado: es tu ajuste", "The test is over: it's your setting"),
        P("Pusiste Sombras en *b*Baja*/b* desde el juego. Se queda así, y no lo tocaré.", "You set Shadows to *b*Low*/b* in the game. It stays like that, and I won't touch it."),
        P("No ofrezco volver a Alta ni a Media: sería pisar lo que elegiste. Lo medido no da para concluir.", "I don't offer going back to High nor Medium: it'd be writing over what you chose. What was measured isn't enough to conclude."),
        btn(L("Entendido", "Got it"), focus=True), chip=chip("", "Tuyo", "Yours"), kind="c-info"))
    out["20-game-updated"] = panel("Hollow Lands", over, card(
        L("El juego se ha actualizado", "The game was updated"),
        P("Las partidas de antes ya no se pueden comparar con las de ahora, y la prueba acaba aquí sin conclusión.", "Sessions from before can't be compared with today's any more, and the test ends here with no conclusion.", True),
        P("Las sombras siguen en Media. Última partida: 57 de 60 FPS, no llega.", "Shadows are still at Medium. Last session: 57 of 60 FPS, not held."),
        btn(back), btn(mine),
        D(*at_medium), kind="c-warn"), keys=READ())
    out["21-end-the-test"] = modal(L("¿Terminar la prueba?", "End the test?"),
                                   P("Llevas 2 partidas antes y 1 después: no da para concluir. Se quedan en tu historial.", "You have 2 sessions before and 1 after: not enough to conclude. They stay in your history."),
                                   P("Las sombras están en Media. Al terminar podrás volver a Alta o dejarlas así.", "Shadows are at Medium. When it ends you can go back to High or leave them."),
                                   D("Al terminar podré proponerte otros cambios. Mientras no decidas entre Alta y Media, quizá no aprenda de lo que juegues.", "Once it ends I can suggest other changes again. Until you decide between High and Medium, I may not learn from what you play."),
                                   two(btn(L("Seguir con ella", "Go on with it"), focus=True), btn(L("Terminar la prueba", "End the test"), "pri")), keys=(("A", L("Elegir", "Select")), ("B", L("Seguir con ella", "Go on with it"))))
    out["22-power-waits"] = panel("Hollow Lands", test_(2), card(
        L("Potencia", "Power"), f"<div class='row'><span>{L('Límite de este juego', 'This game’s limit')}</span><span>15 W</span><span>{L('Última partida', 'Last session')}</span><span>{L('57 de 60 FPS: no llega', '57 of 60 FPS: not held')}</span></div>",
        P("Mis propuestas de potencia *b*esperan*/b*: hay una prueba de gráficos en marcha, y con dos cambios a la vez no se podría comparar.", "My power suggestions *b*wait*/b*: there's a graphics test going on, and with two changes at once it couldn't be compared."),
        btn(L("Ir a la prueba de gráficos", "Go to the graphics test"), focus=True),
        D("Puedes cambiar el límite cuando quieras. Entonces es la prueba la que se pone en pausa.", "You can change the limit whenever you like. Then it's the test that pauses."), chip=chip("", "En espera", "Waiting")))
    out["23-note-unreadable"] = panel("Hollow Lands", over, card(
        L("No puedo leer lo que llevaba la prueba", "I can't read how the test was going"),
        P("Doy la prueba por terminada, sin conclusión. Lo que sí sé es que las sombras estaban en Alta y ahora están en Media.", "I take the test as over, with no conclusion. What I do know is that shadows were at High and now are at Medium.", True),
        P("Última partida: 57 de 60 FPS, no llega.", "Last session: 57 of 60 FPS, not held."),
        btn(back), btn(mine),
        D(*at_medium), kind="c-warn"), keys=DOWN())
    out["25-ended-with-nothing-changed"] = panel("Hollow Lands", over, card(
        L("La prueba terminó sin cambiar nada", "The test ended with nothing changed"),
        P("Pasaron 14 días y quedó en 1 de 2 partidas. Las sombras *b*siguen en Alta*/b*.", "14 days went by and it stopped at 1 of 2 sessions. Shadows are *b*still at High*/b*."),
        P("Sigo aprendiendo de este juego como siempre.", "I go on learning from this game as ever."), btn(L("Entendido", "Got it"), focus=True), kind="c-info"))
    out["26-offer-more-image"] = panel("Nimbus Run", applied, card(
        L("¿Probamos con más reflejos?", "Shall we try more reflections?"),
        P("En tus 2 últimas partidas llegaste a *b*60 FPS, fluido*/b*, y a la gráfica le sobraba.", "In your last 2 sessions you held *b*60 FPS, smooth*/b*, and the GPU had room to spare."),
        f"<div class='row'><span>{L('Reflejos', 'Reflections')}</span><span>{L('Medios → Altos', 'Medium → High')}</span></div>",
        P("Solo compensa si con más imagen sigue llegando a 60.", "It's only worth it if it still holds 60 with more image."),
        btn(L("Ver en qué consiste", "See what it takes"), "pri", True), btn(L("Aplicarlo sin comparar…", "Apply it without comparing…")), btn(L("Ahora no", "Not now")),
        D("El juego guarda los reflejos en dos sitios: cambiaría los dos. Con «Ahora no» no cambia nada, y no insisto.", "The game keeps reflections in two places: I'd change both. With “Not now” nothing changes, and I won't insist."), chip=chip("", "Opcional", "Optional"), kind="c-info"))
    out["27-could-not-write"] = panel("Hollow Lands", test_(1), card(
        L("No he podido aplicarlo", "I couldn't apply it"),
        P("El archivo del juego no se dejó escribir. *b*Las sombras siguen en Alta*/b* y la prueba sigue donde estaba.", "The game's file couldn't be written. *b*Shadows are still at High*/b* and the test is where it was.", True),
        P("*b*Qué hacer:*/b* cierra el juego del todo y vuelve a intentarlo.", "*b*What to do:*/b* close the game completely and try again."),
        btn(L("Reintentar", "Try again"), "pri"), btn(stop), chip=chip("no", "▲ Sin aplicar", "▲ Not applied"), kind="c-warn"), keys=DOWN())
    out["28-worse-during-the-test"] = panel("Hollow Lands", test_(2), card(
        L("La última partida fue peor", "The last session was worse"),
        figures(cmp_((L("FPS (mediana)", "FPS (median)"), "52", "46"), held(no60, f"<span style='color:#f0b35a'>▲ {no60}</span>"), (L("Partidas", "Sessions"), "2", "1"))),
        P("Con una partida no concluyo nada, pero no tienes que esperar al final.", "I conclude nothing from one session, but you don't have to wait for the end."),
        btn(L("Terminar y volver a Alta…", "End it and go back to High…"), "pri"), btn(detail), btn(stop),
        D("Para seguir con la prueba, sal y juega otra partida. No cambio nada por mi cuenta.", "To go on with the test, leave and play another session. I change nothing by myself."), chip=chip("no", "▲ Aviso", "▲ Notice"), kind="c-warn"), keys=READ())
    out["29-apply-without-comparing"] = modal(L("¿Aplicar Sombras: Media sin comparar?", "Apply Shadows: Medium without comparing?"),
                                              P("No empieza ninguna prueba: no sabrás si es este cambio el que ayuda.", "No test begins: you won't know if it's this change that helps."),
                                              f"<div class='row'><span>{L('Sombras', 'Shadows')}</span><span>{L('Alta → Media', 'High → Medium')}</span><span>{L('Los demás gráficos, potencia y FPS', 'Other graphics, power and FPS')}</span><span>{L('no se tocan', 'untouched')}</span></div>",
                                              D("Con el juego abierto, se aplica al cerrarlo. Antes guardo una copia: «Restaurar mis ajustes», en este panel, devuelve todos los gráficos a ella, no solo las sombras, quita el límite de FPS y deja el juego «Sin optimizar».", "With the game open, it's applied when you close it. I keep a copy first: “Restore my settings”, in this panel, puts all the graphics back to it, not only the shadows, removes the FPS limit and leaves the game “Not optimized yet”."),
                                              two(btn(L("Cancelar", "Cancel"), focus=True), btn(L("Aplicar sin comparar", "Apply without comparing"), "pri")))
    told = lambda name, move, said: f"<div class='row'><span>{name}</span><span>{move}</span></div><div class='d'>{said}</div>"  # noqa: E731
    out["30-ask-for-it-again"] = panel("Hollow Lands", applied, card(
        L("Pruebas de este juego", "This game's tests"),
        told(L("Sombras", "Shadows"), L("Alta → Media", "High → Medium"), L("Dijiste «Ahora no» el 12 de diciembre.", "You said “Not now” on 12 December.")),
        btn(L("Ver en qué consiste", "See what it takes"), focus=True),
        told(L("Reflejos", "Reflections"), L("Altos → Medios", "High → Medium"), L("Indicio: parecía que ayudaba.", "Hint: it seemed to help.")),
        btn(L("Repetir la prueba…", "Repeat the test…")),
        D("No te las vuelvo a ofrecer por mi cuenta si nada ha cambiado.", "I don't offer them again by myself if nothing has changed.")))
    sample = lambda k, c, title, verb, note: card(title, P(*verb), D(*note), chip=c, kind=k)  # noqa: E731
    out["24-hint-or-confirmed"] = "<div class='ref'><div><h2>" + L("Indicio", "Hint") + "</h2>" + sample("c-hint", chip("hint", "Indicio", "Hint"), L("Parece que ayuda", "It seems to help"), ("Borde discontinuo, sin marca, y siempre «parece».", "Dashed border, no tick, and always “seems”."),
        ("Volver o dejarla por tu cuenta. Nunca «conservar».", "Go back or leave it yourself. Never “keep”.")) + "<table>" + "".join(f"<tr><td>{L(*r)}</td></tr>" for r in (
            ("Alguna partida sin lugar confirmado, o resolución desconocida", "Some session with no place confirmed, or unknown resolution"), ("No cambia lo recomendado", "It doesn't change what's recommended"), ("No adelanta esta prueba a otras", "It doesn't put this test before others"), ("No la da por hecha: se puede repetir", "It isn't taken as done: it can be repeated"))) + "</table></div><div><h2>" + L("Confirmado", "Confirmed") + "</h2>" + sample(
        "c-ok", chip("ok", "✔ Confirmado", "✔ Confirmed"), L("Bajar las sombras ayuda aquí", "Lower shadows help here"), ("Borde continuo, marca y texto. Se afirma, y solo «aquí».", "Solid border, tick and text. It's stated, and only “here”."),
        ("Si ayuda, conservar o volver. Si no, volver o dejarla por tu cuenta.", "If it helps, keep or go back. If not, go back or leave it yourself.")) + "<table>" + "".join(f"<tr><td>{L(*r)}</td></tr>" for r in (
            ("El jugador dijo que sí al mismo lugar en todas, antes y después", "The player said yes to the same place in all of them, before and after"), ("Mismo juego, objetivo, límite, pantalla, resolución y cargador", "Same game, target, limit, screen, resolution and charger"), ("También puede confirmar que no sirve", "It can also confirm that it's no use"), ("Más imagen: solo si todas llegaron al objetivo con fluidez", "More image: only if all of them held the target smoothly"))) + "</table></div></div>"
    return out


ENGLISH = tuple(f"{n:02d}" for n in (1, 3, 4, 7, 9, 10, 13, 14, 15, 16, 17, 21, 26, 28, 29, 30))  # the longest ones

def main():
    global LANG
    chrome = shlex.split(sys.argv[1]) if len(sys.argv) > 1 else ["flatpak", "run", "--filesystem=/tmp", "com.google.Chrome"]
    work = Path(tempfile.mkdtemp(prefix="b06-screens-", dir=None))
    try:
        for LANG in (0, 1):  # noqa: PLW0603
            for name, body in screens().items():
                if LANG and name[:2] not in ENGLISH:
                    continue
                wide = "class='panel'" not in body
                page, shot = work / f"{name}{'-en' * LANG}.html", work / f"{name}{'-en' * LANG}.png"
                page.write_text(f"<!doctype html><meta charset=utf-8><style>{CSS}</style>{body}")
                subprocess.run([*chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", f"--user-data-dir={work / 'profile'}", "--host-resolver-rules=MAP * ~NOTFOUND", f"--force-device-scale-factor={1.5 if wide else 2}",
                                f"--window-size={'854,508' if wide else '320,508'}", f"--screenshot={shot}", page.as_uri()], check=True, capture_output=True, timeout=60)
                shutil.copy(shot, HERE / shot.name)
                print(shot.name)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
