# About This Linux

[English](README.md) · **Español** · [Descargas](https://github.com/emtt03/about-this-linux/releases/tag/v1.0.0)

**1.0.0** · Linux · Python 3.10+ · GTK 3 · [Licencia MIT](LICENSE)

About This Linux reúne en una sola ventana el modelo del equipo, el procesador, los gráficos, la memoria RAM, el disco de arranque y la distribución de Linux. También genera informes en texto y JSON desde la terminal, incluso en sesiones SSH.

| Tema claro | Tema oscuro |
| :---: | :---: |
| ![About This Linux en un ThinkPad con Fedora, tema claro](assets/light.png) | ![About This Linux en el mismo equipo, tema oscuro](assets/dark.png) |

## Características

- La ilustración cambia según el equipo detectado, portátil o de escritorio.
- La interfaz está disponible en español e inglés y se adapta al tema claro u oscuro del escritorio.
- La tarjeta muestra la capacidad de la RAM y, cuando el sistema lo permite, su tipo.
- **Más información** abre los ajustes del escritorio o una vista interna con detalles del sistema, las pantallas y el almacenamiento.

## Instalación

Descarga el paquete de tu distribución y ejecuta el comando desde la carpeta donde lo guardaste.

| Distribución | Descarga | Comando |
| --- | --- | --- |
| Debian, Ubuntu, Raspberry Pi OS | [DEB](https://github.com/emtt03/about-this-linux/releases/download/v1.0.0/about-this-linux_1.0.0-1_all.deb) | `sudo apt install ./about-this-linux_1.0.0-1_all.deb` |
| Fedora | [RPM](https://github.com/emtt03/about-this-linux/releases/download/v1.0.0/about-this-linux-1.0.0-1.noarch.rpm) | `sudo dnf install ./about-this-linux-1.0.0-1.noarch.rpm` |

### Instalación por usuario

Con los [requisitos](#requisitos) instalados, descomprime el código fuente y ejecuta `sh install.sh` desde la carpeta del proyecto, sin `sudo`. Para desinstalarlo, ejecuta `sh uninstall.sh` desde esa misma carpeta.

Para probar la aplicación sin instalarla, ejecuta `python3 about-this-linux.py`.

### Abrir la aplicación

Busca **About This Linux** en el menú de aplicaciones o ejecuta `ablinux`. Si la terminal no encuentra el comando tras la instalación por usuario, usa `~/.local/bin/ablinux` o añade `~/.local/bin` a tu `PATH`.

## Interfaz de terminal

Los comandos `ablinux` y `about-this-linux` ofrecen las mismas opciones.

| Opción | Función |
| --- | --- |
| `--text` | Informe de texto |
| `--json` | Datos estructurados en JSON |
| `--lang` | Idioma de la interfaz y del informe de texto (`es`, `en`) |
| `--theme` | Tema del escritorio (`auto`), claro (`light`) u oscuro (`dark`) |
| `--version` | Versión de la aplicación |
| `--help` | Ayuda de la terminal |

## Requisitos

Los informes de terminal solo requieren Python 3.10 o superior. La interfaz gráfica utiliza GTK 3 a partir de la versión 3.22, PyGObject y librsvg para las ilustraciones.

| Distribución | Paquetes de la interfaz gráfica |
| --- | --- |
| Debian y derivadas | `python3-gi` `gir1.2-gtk-3.0` `librsvg2-common` |
| Fedora | `python3-gobject` `gtk3` `librsvg2` |
| Arch Linux y derivadas | `python-gobject` `gtk3` `librsvg` |

[Formatos de distribución](packaging/README.md) · [Historial de cambios](CHANGELOG.md) · [Problemas del proyecto](https://github.com/emtt03/about-this-linux/issues) · [Emtt03](https://github.com/emtt03)
