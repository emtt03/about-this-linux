Name:           about-this-linux
Version:        @VERSION@
Release:        1
Summary:        Compact system information viewer for Linux
License:        MIT
URL:            https://github.com/emtt03/about-this-linux
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch
Requires:       python3 >= 3.10
Requires:       python3-gobject
Requires:       gtk3 >= 3.22
Requires:       librsvg2

%description
View hardware and Linux distribution information in a GTK window or
print a text or JSON report from the command line.

%prep
%setup -q

%install
mkdir -p "%{buildroot}"
cp -a usr "%{buildroot}/"

%files
%{_bindir}/ablinux
%{_bindir}/about-this-linux
%{_datadir}/%{name}/
%{_datadir}/applications/dev.aboutthislinux.AboutThisLinux.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
%license %{_datadir}/licenses/%{name}/LICENSE
