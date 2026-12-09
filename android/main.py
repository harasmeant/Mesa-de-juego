"""Mesa de juego para Android: solo la app del jugador (la mesa la administra el máster en su ordenador).
pyside6-android-deploy exige que la entrada se llame main.py; construir.sh lo copia junto a los módulos."""
import sys

from PySide6.QtWidgets import QApplication, QDialog

from mesa import apply_palette, load_theme


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Mesa de juego')
    theme = load_theme()
    apply_palette(app, theme[0])
    from inicio import Inicio
    from jugador import Jugador
    start = Inicio(theme, master=False)
    start.showMaximized()
    if start.exec() != QDialog.DialogCode.Accepted or not start.choice:
        sys.exit(0)
    window = Jugador(theme)
    window.showMaximized()
    if start.choice[1]:
        window.entrar(start.choice[1])
    else:
        window.conectar()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
