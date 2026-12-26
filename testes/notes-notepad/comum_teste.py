import os, sys, cairo
if not os.environ.get("XDG_CONFIG_HOME", "").startswith("/tmp/") or os.environ.get("GDK_BACKEND") != "broadway":
    raise SystemExit("Use o testar.sh")
import gi
gi.require_version("Gdk", "3.0"); gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk
Gtk.Settings.get_default().set_property('gtk-xft-dpi', 98304); Gdk.Screen.get_default().set_resolution(96)
falhas, feitos = [], [0]
def ok(c, nome):
    feitos[0] += 1
    print(("ok: " if c else "FALHA: ") + nome, flush=True)
    if not c: falhas.append(nome)
def foto(j, arq):
    a = j.get_allocation()
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, a.width, a.height)
    j.draw(cairo.Context(s)); s.write_to_png(arq)
def rodar(passos):
    g = passos()
    def anda():
        try: GLib.timeout_add(next(g), anda)
        except StopIteration:
            print(f"{feitos[0]} conferidos, {len(falhas)} falhas", *falhas, sep="\n", flush=True); os._exit(bool(falhas))
        except Exception:
            import traceback; traceback.print_exc(); os._exit(3)
        return False
    GLib.idle_add(anda)
def cor_media(arq, x, y):
    s = cairo.ImageSurface.create_from_png(arq); d = s.get_data(); i = y * s.get_stride() + x * 4
    return tuple(d[i + k] for k in (2, 1, 0, 3))
