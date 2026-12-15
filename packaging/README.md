# Distribución de About This Linux

El proyecto incluye un generador de paquetes para DEB, RPM y AppImage. Los tres formatos comparten el código de la aplicación, el icono SVG y la entrada del menú de escritorio.

| Formato | Destino | Arquitectura | Herramienta |
| --- | --- | --- | --- |
| DEB | Debian y derivadas | `all` | `dpkg-deb` |
| RPM | Fedora | `noarch` | `rpmbuild` |
| AppImage | Linux | `x86_64` o `aarch64` | `appimage-builder` |

## Paquetes nativos

DEB y RPM declaran Python, GTK y las bibliotecas gráficas como dependencias del sistema. Ambos incluyen los comandos `ablinux` y `about-this-linux` en `/usr/bin`. La definición del paquete RPM se encuentra en [about-this-linux.spec](about-this-linux.spec).

## AppImage experimental

La receta [AppImageBuilder.yml](AppImageBuilder.yml) utiliza paquetes de Debian 12 para incluir Python y las bibliotecas gráficas. Cada arquitectura requiere una imagen independiente.

## Versión e integridad

El generador [build.py](build.py) toma la versión de [about_linux/__init__.py](../about_linux/__init__.py). La carpeta `dist/` contiene los paquetes generados y el archivo `SHA256SUMS` con sus sumas de verificación.

[About This Linux](../README.md) · [Licencia MIT](../LICENSE)
