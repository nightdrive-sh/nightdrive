# The image of `config/sandbox/splash-vm`: a Fedora with a kernel, dracut and Plymouth, which its virtual machine boots.
ARG FEDORA=45
FROM registry.fedoraproject.org/fedora:${FEDORA}
RUN dnf install -y --setopt=install_weak_deps=False kernel-core kernel-modules-core kernel-modules dracut systemd \
      systemd-udev dbus-broker util-linux cryptsetup e2fsprogs qemu-img kbd xkeyboard-config jetbrains-mono-fonts ImageMagick jq \
      plymouth plymouth-scripts plymouth-plugin-script plymouth-plugin-label plymouth-plugin-two-step plymouth-theme-spinner \
 && dnf clean all
