#!/usr/bin/env python3
"""Pilote une VM QEMU (KVM) par sa console série, pour tester ECOS sans intervention.

Utilisé par tests/scenario.py. Sous Linux / WSL, avec qemu-system-x86_64 et /dev/kvm.
"""
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestError(Exception):
    pass


class VM:
    def __init__(self, name, mem=3072, iso=None, disks=(), live_variant="virt", flavor=None, log=None,
                 cdrom=None):
        self.name = name
        flavor = flavor or live_variant   # noyau : virt -> vmlinuz-virt, standard -> vmlinuz-lts
        cmd = [
            "qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-smp", "2", "-m", str(mem),
            "-display", "none", "-serial", "stdio", "-monitor", "none",
            # ipv6=off : WSL ne route pas l'IPv6 du réseau QEMU (chaque connexion échouerait d'abord en v6).
            "-nic", "user,model=virtio-net-pci,ipv6=off",
        ]
        for d in disks:
            cmd += ["-drive", f"file={d},if=virtio,format=qcow2"]
        if cdrom:
            # ISO insérée comme une clé/CD, démarrage sur le disque (test de ecos upgrade).
            cmd += ["-cdrom", cdrom, "-boot", "c"]
        if iso:
            # Démarrage direct du noyau de l'ISO avec la console série activée.
            src = os.path.join(ROOT, "iso-src", live_variant, "boot")
            cmd += [
                "-cdrom", iso,
                "-kernel", os.path.join(src, f"vmlinuz-{flavor}"),
                "-initrd", os.path.join(src, f"initramfs-{flavor}"),
                "-append", "modules=loop,squashfs,sd-mod,usb-storage console=ttyS0,115200",
            ]
        self.log = open(log or os.path.join(ROOT, "out", f"vm-{name}.log"), "ab", buffering=0)
        self.log.write(f"\n===== {time.ctime()} : {' '.join(cmd)}\n".encode())
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, bufsize=0)
        self.buf = b""
        self.pos = 0
        self.lock = threading.Lock()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while True:
            chunk = self.p.stdout.read(4096)
            if not chunk:
                break
            self.log.write(chunk)
            with self.lock:
                self.buf += chunk

    def send(self, text):
        self.p.stdin.write(text.encode() + b"\r")
        self.p.stdin.flush()

    def expect(self, patterns, timeout=60):
        """Attend l'un des motifs (regex) ; renvoie (indice, match). Consomme la sortie."""
        if isinstance(patterns, str):
            patterns = [patterns]
        regs = [re.compile(p.encode(), re.M) for p in patterns]
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                data = self.buf[self.pos:]
                best = None
                for i, r in enumerate(regs):
                    m = r.search(data)
                    if m and (best is None or m.start() < best[1].start()):
                        best = (i, m)
                if best:
                    self.pos += best[1].end()
                    return best
            if self.p.poll() is not None:
                raise TestError(f"QEMU s'est arrêté (attente de {patterns})")
            time.sleep(0.2)
        with self.lock:
            tail = self.buf[-600:].decode(errors="replace")
        raise TestError(f"délai dépassé ({timeout}s) en attendant {patterns}\n--- fin de la console ---\n{tail}")

    def run(self, command, timeout=120, answers=(), ok=(0,)):
        """Lance une commande shell, répond aux questions (regex -> réponse), renvoie (code, sortie)."""
        start = self.pos
        self.send(f"{command}; echo __RC=$?__")
        pats = [r"__RC=(\d+)__"] + [a[0] for a in answers]
        while True:
            i, m = self.expect(pats, timeout)
            if i == 0:
                rc = int(m.group(1))
                out = self.buf[start:self.pos].decode(errors="replace")
                if ok is not None and rc not in ok:
                    raise TestError(f"'{command}' a échoué (code {rc}) :\n{out[-1500:]}")
                return rc, out
            self.send(answers[i - 1][1])

    def login(self, user, password=None, timeout=180):
        self.expect(r"login: ?$", timeout)
        self.send(user)
        if password is not None:
            self.expect(r"[Pp]assword: ?$", 30)
            self.send(password)
        # Le shell de BusyBox suit l'invite d'une requête de position du curseur (ESC[6n).
        self.expect(r"[#$] ?(\x1b\[\d*n)?$", 30)
        self.send("export PS1='$ ' TERM=dumb; stty cols 200 2>/dev/null")
        time.sleep(1)

    def stop(self):
        if self.p.poll() is None:
            try:
                self.send("poweroff")
                self.p.wait(60)
            except Exception:
                self.p.kill()


def step(title):
    print(f"\n### {title}", flush=True)


def show(out, lines=25):
    """Affiche la fin utile d'une sortie (sans la ligne de commande ni le marqueur)."""
    out = re.sub(r"\x1b[78]|\x1b\[[0-9;?]*[A-Za-z]", "", out)   # séquences de terminal
    out = re.sub(r"\s*\d+% [█ ]+", "", out)                       # barres de progression apk
    rows = [r for r in out.replace("\r", "").split("\n") if "__RC=" not in r]
    print("\n".join(rows[-lines:]), flush=True)


if __name__ == "__main__":
    sys.exit("Module utilisé par tests/scenario.py")
